"""Business orchestration for YouTube ingestion, transcripts, uploads, and jobs."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from app.db.models.lecture import Lecture
from app.db.models.processing_job import ProcessingJob
from app.db.models.source import Source
from app.db.models.transcript import Transcript
from app.ingestion.contracts import YouTubeVideoMetadata
from app.ingestion.youtube_client import YouTubeClient
from app.ingestion.youtube_url import parse_youtube_url
from app.jobs.runner import JobRunner
from app.providers.contracts import TranscriptionRequest
from app.providers.exceptions import ProviderConfigurationError
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import SecretStore
from app.repositories.job_repository import JobRepository
from app.repositories.source_repository import SourceRepository
from app.schemas.ingestion import (
    LecturePreviewItem,
    LectureResponse,
    LectureSelectionUpdateRequest,
    ManualSourceCreateRequest,
    SourceCreateRequest,
    SourceDetailResponse,
    SourcePreviewResponse,
)
from app.schemas.project import ProjectCreateRequest
from app.services.project_service import ProjectService
from app.transcripts.contracts import TranscriptSegmentContract
from app.transcripts.interfaces import BaseTranscriptSource
from app.transcripts.pdf_extractor import (
    compute_text_shingle_similarity,
    extract_pdf_document,
)
from app.transcripts.subtitle_parser import (
    format_transcript_srt,
    format_transcript_txt,
    format_transcript_vtt,
)
from app.transcripts.upload_security import (
    safe_delete_stored_file,
    validate_and_decode_manual_transcript,
    validate_and_decode_subtitle,
    validate_and_store_audio,
)
from app.transcripts.youtube_captions import OfficialYouTubeCaptionSource


def serialize_lecture(lecture: Lecture) -> LectureResponse:
    has_transcript = (
        lecture.transcript is not None and lecture.transcript.status == "completed"
    )
    return LectureResponse(
        id=lecture.id,
        source_id=lecture.source_id,
        youtube_video_id=lecture.youtube_video_id,
        title=lecture.title,
        description=lecture.description,
        channel_name=lecture.channel_name,
        channel_id=lecture.channel_id,
        duration_seconds=lecture.duration_seconds,
        published_at=lecture.published_at,
        original_url=lecture.original_url,
        playlist_position=lecture.playlist_position,
        thumbnail_url=lecture.thumbnail_url,
        availability_status=lecture.availability_status,
        processing_status=lecture.processing_status,
        is_selected=lecture.is_selected,
        has_transcript=has_transcript,
        has_uploaded_audio=bool(lecture.uploaded_audio_path),
        created_at=lecture.created_at,
        updated_at=lecture.updated_at,
    )


def serialize_source_detail(source: Source) -> SourceDetailResponse:
    return SourceDetailResponse(
        id=source.id,
        project_id=source.project_id,
        user_id=source.user_id,
        source_type=source.source_type,
        source_url=source.source_url,
        original_url=source.original_url,
        youtube_video_id=source.youtube_video_id,
        youtube_playlist_id=source.youtube_playlist_id,
        title=source.title,
        description=source.description,
        channel_name=source.channel_name,
        channel_id=source.channel_id,
        thumbnail_url=source.thumbnail_url,
        total_videos=source.total_videos,
        file_sha256=source.file_sha256,
        document_filename=source.document_filename,
        page_count=source.page_count,
        duplicate_status=getattr(source, "_duplicate_status", None),
        duplicate_source_ids=list(getattr(source, "_duplicate_source_ids", [])),
        near_duplicate_source_ids=list(getattr(source, "_near_duplicate_source_ids", [])),
        ingestion_warnings=list(getattr(source, "_ingestion_warnings", [])),
        created_at=source.created_at,
        updated_at=source.updated_at,
        lectures=[serialize_lecture(lec) for lec in source.lectures],
    )


class IngestionService:
    """Coordinates YouTube metadata ingestion, transcript acquisition, uploads, and jobs."""

    def __init__(
        self,
        db: Session,
        *,
        session_factory: sessionmaker[Session],
        settings: Settings | None = None,
        youtube_client: YouTubeClient | None = None,
        transcript_source: BaseTranscriptSource | None = None,
        provider_registry: ProviderRegistry | None = None,
        secret_store: SecretStore | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = SourceRepository(db)
        self.job_repo = JobRepository(db)
        self.projects = ProjectService(db)
        self.youtube = youtube_client or YouTubeClient(self.settings)
        self.transcript_source = transcript_source or OfficialYouTubeCaptionSource(self.settings)
        self._custom_registry_injected = provider_registry is not None
        self.secret_store = secret_store
        self.registry = provider_registry or ProviderRegistry(self.settings)
        self.job_runner = JobRunner(session_factory=session_factory, settings=self.settings)

    async def preview_url(
        self,
        *,
        url: str,
        include_playlist: bool = True,
    ) -> SourcePreviewResponse:
        parsed = parse_youtube_url(url)

        if parsed.playlist_id and (parsed.detected_type == "playlist" or include_playlist):
            playlist = await self.youtube.get_playlist(parsed.playlist_id)
            return SourcePreviewResponse(
                detected_type=parsed.detected_type,
                canonical_url=parsed.canonical_url,
                youtube_video_id=parsed.video_id,
                youtube_playlist_id=playlist.youtube_playlist_id,
                title=playlist.title,
                description=playlist.description,
                channel_name=playlist.channel_name,
                channel_id=playlist.channel_id,
                thumbnail_url=playlist.thumbnail_url,
                total_videos=playlist.total_videos,
                videos=[
                    LecturePreviewItem.model_validate(v.model_dump()) for v in playlist.videos
                ],
            )

        assert parsed.video_id is not None
        video = await self.youtube.get_video(parsed.video_id)
        return SourcePreviewResponse(
            detected_type="video",
            canonical_url=f"https://www.youtube.com/watch?v={video.youtube_video_id}",
            youtube_video_id=video.youtube_video_id,
            youtube_playlist_id=None,
            title=video.title,
            description=video.description,
            channel_name=video.channel_name,
            channel_id=video.channel_id,
            thumbnail_url=video.thumbnail_url,
            total_videos=1 if video.availability_status == "available" else 0,
            videos=[LecturePreviewItem.model_validate(video.model_dump())],
        )

    async def create_source(
        self,
        *,
        user_id: UUID,
        payload: SourceCreateRequest,
    ) -> Source:
        if payload.project_id is not None:
            self.projects.get_owned_project(project_id=payload.project_id, user_id=user_id)

        parsed = parse_youtube_url(payload.url)
        use_playlist = bool(
            parsed.playlist_id and (parsed.detected_type == "playlist" or payload.include_playlist)
        )
        check_video_id = None if use_playlist else parsed.video_id
        check_playlist_id = parsed.playlist_id if use_playlist else None

        existing = self.repo.find_duplicate_source(
            user_id=user_id,
            project_id=payload.project_id,
            youtube_video_id=check_video_id,
            youtube_playlist_id=check_playlist_id,
        )
        if existing is not None:
            raise ConflictError(
                "This YouTube source has already been added to this workspace.",
                details={"existing_source_id": str(existing.id)},
            )

        selected_set = (
            set(payload.selected_video_ids) if payload.selected_video_ids is not None else None
        )

        if use_playlist and parsed.playlist_id:
            playlist = await self.youtube.get_playlist(parsed.playlist_id)
            if not playlist.videos:
                raise BadRequestError(
                    "The submitted YouTube playlist is empty and contains no lectures."
                )
            return self.repo.create_source_with_lectures(
                user_id=user_id,
                project_id=payload.project_id,
                source_type="youtube_playlist",
                source_url=f"https://www.youtube.com/playlist?list={playlist.youtube_playlist_id}",
                original_url=parsed.original_url,
                youtube_video_id=parsed.video_id,
                youtube_playlist_id=playlist.youtube_playlist_id,
                title=playlist.title,
                description=playlist.description,
                channel_name=playlist.channel_name,
                channel_id=playlist.channel_id,
                thumbnail_url=playlist.thumbnail_url,
                total_videos=playlist.total_videos,
                videos=playlist.videos,
                selected_video_ids=selected_set,
            )

        assert parsed.video_id is not None
        video = await self.youtube.get_video(parsed.video_id)
        if video.availability_status != "available":
            raise BadRequestError(
                f"Cannot ingest video '{video.youtube_video_id}' "
                f"(status: {video.availability_status})."
            )
        return self.repo.create_source_with_lectures(
            user_id=user_id,
            project_id=payload.project_id,
            source_type="youtube_video",
            source_url=f"https://www.youtube.com/watch?v={video.youtube_video_id}",
            original_url=parsed.original_url,
            youtube_video_id=video.youtube_video_id,
            youtube_playlist_id=None,
            title=video.title,
            description=video.description,
            channel_name=video.channel_name,
            channel_id=video.channel_id,
            thumbnail_url=video.thumbnail_url,
            total_videos=1,
            videos=[video],
            selected_video_ids=selected_set,
        )

    def _persist_manual_source_and_transcript(
        self,
        *,
        user_id: UUID,
        title: str,
        description: str | None,
        project_id: UUID | None,
        new_project_title: str | None,
        language: str,
        raw_bytes: bytes,
        filename: str | None,
        format_hint: str,
    ) -> Source:
        resolved_project_id = project_id
        if resolved_project_id is not None:
            self.projects.get_owned_project(project_id=resolved_project_id, user_id=user_id)
        elif new_project_title and new_project_title.strip():
            created_project = self.projects.create_project(
                user_id=user_id,
                payload=ProjectCreateRequest(
                    title=new_project_title.strip()[:200],
                    description="Course workspace created via manual transcript ingestion.",
                    source_type="manual_transcript",
                ),
            )
            resolved_project_id = created_project.id

        is_pdf = (
            (format_hint or "").strip().lower() == "pdf"
            or (filename or "").strip().lower().endswith(".pdf")
            or raw_bytes[:5] == b"%PDF-"
        )

        cleaned_title = title.strip()[:300]
        if not cleaned_title:
            raise BadRequestError("Lecture title cannot be empty.")

        manual_key = f"manual_{uuid4().hex[:12]}"
        file_sha256: str | None = None
        document_filename: str | None = None
        page_count: int | None = None
        ingestion_warnings: list[str] = []
        duplicate_status: str | None = None
        duplicate_source_ids: list[UUID] = []
        near_duplicate_source_ids: list[UUID] = []

        if is_pdf:
            extracted = extract_pdf_document(
                raw_bytes,
                filename=filename,
                max_bytes=self.settings.MAX_PDF_UPLOAD_BYTES,
            )
            source_method = "pdf_document"
            segments = extracted.segments
            full_text = extracted.full_text
            file_sha256 = extracted.file_sha256
            document_filename = extracted.filename
            page_count = extracted.page_count
            ingestion_warnings = list(extracted.warnings)
            source_type = "pdf_document"
            manual_url = f"pdf://document/{manual_key}"
            channel_label = "PDF Document"
            duration_seconds = None
            job_type = "pdf_document_import"

            existing_pdf_sources = list(
                self.db.scalars(
                    select(Source)
                    .options(selectinload(Source.lectures))
                    .where(
                        Source.user_id == user_id,
                        Source.source_type == "pdf_document",
                    )
                )
            )
            for existing in existing_pdf_sources:
                if existing.file_sha256 and existing.file_sha256 == file_sha256:
                    duplicate_source_ids.append(existing.id)
                    continue
                for lec in existing.lectures:
                    if lec.transcript and lec.transcript.full_text:
                        sim = compute_text_shingle_similarity(
                            full_text, lec.transcript.full_text
                        )
                        if sim >= 0.55:
                            near_duplicate_source_ids.append(existing.id)
                            break
            if duplicate_source_ids:
                duplicate_status = "exact_duplicate"
            elif near_duplicate_source_ids:
                duplicate_status = "near_duplicate"
            else:
                duplicate_status = "none"
        else:
            source_method, segments, _ = validate_and_decode_manual_transcript(
                raw_bytes,
                filename=filename,
                max_bytes=self.settings.MAX_SUBTITLE_UPLOAD_BYTES,
                format_hint=format_hint,
            )
            source_type = "manual_transcript"
            manual_url = f"manual://transcript/{manual_key}"
            channel_label = "Manual Transcript"
            duration_seconds = int(round(segments[-1].end_time)) if segments else None
            full_text = "\n".join(seg.text for seg in segments)
            job_type = "manual_transcript_import"

        source = self.repo.create_source_with_lectures(
            user_id=user_id,
            project_id=resolved_project_id,
            source_type=source_type,
            source_url=manual_url,
            original_url=manual_url,
            youtube_video_id=None,
            youtube_playlist_id=None,
            title=cleaned_title,
            description=description.strip() if description and description.strip() else None,
            channel_name=channel_label,
            channel_id=None,
            thumbnail_url=None,
            total_videos=1,
            videos=[
                YouTubeVideoMetadata(
                    youtube_video_id=manual_key,
                    title=cleaned_title,
                    description=(
                        description.strip() if description and description.strip() else None
                    ),
                    channel_name=channel_label,
                    duration_seconds=duration_seconds,
                    original_url=manual_url,
                    playlist_position=0,
                    availability_status="available",
                )
            ],
            selected_video_ids={manual_key},
            file_sha256=file_sha256,
            document_filename=document_filename,
            page_count=page_count,
        )

        lecture = source.lectures[0]
        cleaned_lang = language.strip() or "en"
        self.repo.upsert_transcript(
            lecture,
            language=cleaned_lang,
            original_language=cleaned_lang,
            source_method=source_method,
            full_text=full_text,
            status="completed",
            failure_reason=None,
            segments=segments,
        )

        self.db.add(
            ProcessingJob(
                user_id=user_id,
                source_id=source.id,
                lecture_id=lecture.id,
                job_type=job_type,
                status="completed",
                progress=100,
                attempts=1,
                max_attempts=1,
                execution_mode="synchronous",
                completed_at=datetime.now(UTC),
            )
        )
        self.db.commit()
        self.db.refresh(source)
        source._duplicate_status = duplicate_status  # type: ignore[attr-defined]
        source._duplicate_source_ids = duplicate_source_ids  # type: ignore[attr-defined]
        source._near_duplicate_source_ids = near_duplicate_source_ids  # type: ignore[attr-defined]
        source._ingestion_warnings = ingestion_warnings  # type: ignore[attr-defined]
        return source

    def create_manual_source(
        self,
        *,
        user_id: UUID,
        payload: ManualSourceCreateRequest,
    ) -> Source:
        return self._persist_manual_source_and_transcript(
            user_id=user_id,
            title=payload.title,
            description=payload.description,
            project_id=payload.project_id,
            new_project_title=payload.new_project_title,
            language=payload.language,
            raw_bytes=payload.transcript_text.encode("utf-8"),
            filename=None,
            format_hint=payload.transcript_format,
        )

    def create_manual_source_from_upload(
        self,
        *,
        user_id: UUID,
        title: str,
        description: str | None,
        project_id: UUID | None,
        new_project_title: str | None,
        language: str,
        transcript_format: str,
        raw_bytes: bytes,
        filename: str | None,
    ) -> Source:
        return self._persist_manual_source_and_transcript(
            user_id=user_id,
            title=title,
            description=description,
            project_id=project_id,
            new_project_title=new_project_title,
            language=language,
            raw_bytes=raw_bytes,
            filename=filename,
            format_hint=transcript_format,
        )

    def get_owned_source(self, *, source_id: UUID, user_id: UUID) -> Source:
        source = self.repo.get_source_by_id(source_id)
        if source is None:
            raise NotFoundError("Source not found.")
        if source.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this source.")
        return source

    def get_owned_lecture(self, *, lecture_id: UUID, user_id: UUID) -> Lecture:
        lecture = self.repo.get_lecture_by_id(lecture_id)
        if lecture is None:
            raise NotFoundError("Lecture not found.")
        if lecture.source.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this lecture.")
        return lecture

    def update_selection(
        self,
        *,
        source_id: UUID,
        user_id: UUID,
        payload: LectureSelectionUpdateRequest,
    ) -> Source:
        source = self.get_owned_source(source_id=source_id, user_id=user_id)
        selected_ids = (
            set(payload.selected_video_ids) if payload.selected_video_ids is not None else None
        )
        return self.repo.update_lecture_selection(
            source,
            selected_video_ids=selected_ids,
            select_all=payload.select_all,
        )

    def delete_owned_source(self, *, source_id: UUID, user_id: UUID) -> None:
        source = self.get_owned_source(source_id=source_id, user_id=user_id)
        for lecture in source.lectures:
            safe_delete_stored_file(
                lecture.uploaded_audio_path,
                storage_dir=self.settings.UPLOAD_STORAGE_DIR,
            )
        self.repo.delete_source(source)

    def request_transcript_acquisition(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        language: str | None,
        background_tasks: BackgroundTasks,
    ) -> ProcessingJob:
        lecture = self.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        if lecture.availability_status != "available":
            raise BadRequestError(
                f"Lecture is not available for caption retrieval ({lecture.availability_status})."
            )

        job = self.job_runner.enqueue_or_reject_duplicate(
            self.db,
            user_id=user_id,
            source_id=lecture.source_id,
            lecture_id=lecture.id,
            job_type="transcript_acquire",
            dedup_key=f"transcript:{lecture.id}",
        )
        lecture.processing_status = "acquiring_transcript"
        self.db.add(lecture)
        self.db.commit()

        target_lecture_id = lecture.id
        target_video_id = lecture.youtube_video_id
        transcript_source = self.transcript_source
        job_runner = self.job_runner

        async def _work(job_db: Session, job_id: UUID) -> None:
            job_runner.update_job_state(
                job_id, status="acquiring_transcript", progress=45
            )
            contract = await transcript_source.get_transcript(target_video_id, language=language)
            repo = SourceRepository(job_db)
            lec = repo.get_lecture_by_id(target_lecture_id)
            if lec is None:
                raise NotFoundError("Lecture was deleted during processing.")

            if contract.acquisition_status != "completed" or not contract.segments:
                repo.upsert_transcript(
                    lec,
                    language=contract.language,
                    original_language=contract.original_language,
                    source_method=contract.source_method,
                    full_text="",
                    status="unavailable",
                    failure_reason=contract.failure_reason,
                    segments=[],
                )
                raise BadRequestError(
                    contract.failure_reason
                    or "Transcript could not be acquired from permitted YouTube sources."
                )

            repo.upsert_transcript(
                lec,
                language=contract.language,
                original_language=contract.original_language,
                source_method=contract.source_method,
                full_text=contract.transcript_text,
                status="completed",
                failure_reason=None,
                segments=contract.segments,
            )

        background_tasks.add_task(
            self.job_runner.execute_job,
            job.id,
            _work,
            initial_status="acquiring_transcript",
        )
        return job

    def upload_subtitle_transcript(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        raw_bytes: bytes,
        filename: str | None,
        language: str,
    ) -> Transcript:
        lecture = self.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        source_method, segments, _ = validate_and_decode_subtitle(
            raw_bytes,
            filename=filename,
            max_bytes=self.settings.MAX_SUBTITLE_UPLOAD_BYTES,
        )
        full_text = "\n".join(seg.text for seg in segments)
        transcript = self.repo.upsert_transcript(
            lecture,
            language=language.strip() or "en",
            original_language=language.strip() or "en",
            source_method=source_method,
            full_text=full_text,
            status="completed",
            failure_reason=None,
            segments=segments,
        )

        # Record completed audit job for upload visibility on processing dashboard
        now = datetime.now(UTC)
        self.db.add(
            ProcessingJob(
                user_id=user_id,
                source_id=lecture.source_id,
                lecture_id=lecture.id,
                job_type="subtitle_parse",
                status="completed",
                progress=100,
                attempts=1,
                max_attempts=1,
                execution_mode="synchronous",
                completed_at=now,
            )
        )
        self.db.commit()
        return transcript

    def upload_authorized_audio(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        raw_bytes: bytes,
        filename: str | None,
        language: str | None,
        user_authorized: bool,
        background_tasks: BackgroundTasks,
        allow_mock_in_tests: bool = False,
    ) -> ProcessingJob:
        if not user_authorized:
            raise BadRequestError(
                "You must confirm authorization to process this audio file before uploading."
            )
        lecture = self.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)

        stored = validate_and_store_audio(
            raw_bytes,
            filename=filename,
            max_bytes=self.settings.MAX_AUDIO_UPLOAD_BYTES,
            max_duration_seconds=self.settings.MAX_AUDIO_DURATION_SECONDS,
            storage_dir=self.settings.UPLOAD_STORAGE_DIR,
        )

        # Replace any previously stored audio file for this lecture
        if lecture.uploaded_audio_path and lecture.uploaded_audio_path != stored.stored_path:
            safe_delete_stored_file(
                lecture.uploaded_audio_path,
                storage_dir=self.settings.UPLOAD_STORAGE_DIR,
            )
        lecture.uploaded_audio_path = stored.stored_path
        self.db.add(lecture)
        self.db.commit()

        return self._enqueue_audio_transcription_job(
            user_id=user_id,
            lecture=lecture,
            stored_path=stored.stored_path,
            language=language,
            background_tasks=background_tasks,
            allow_mock_in_tests=allow_mock_in_tests,
        )

    def _enqueue_audio_transcription_job(
        self,
        *,
        user_id: UUID,
        lecture: Lecture,
        stored_path: str,
        language: str | None,
        background_tasks: BackgroundTasks,
        allow_mock_in_tests: bool = False,
    ) -> ProcessingJob:
        lecture.processing_status = "transcribing"
        self.db.add(lecture)
        self.db.commit()

        job = self.job_runner.enqueue_or_reject_duplicate(
            self.db,
            user_id=user_id,
            source_id=lecture.source_id,
            lecture_id=lecture.id,
            job_type="audio_transcribe",
            dedup_key=f"audio:{lecture.id}",
        )

        provider_name = self.settings.TRANSCRIPTION_PROVIDER
        target_lecture_id = lecture.id
        registry = self.registry
        if not self._custom_registry_injected and provider_name == "openai_whisper":
            from app.services.provider_manager_service import ProviderManagerService

            _, _, registry = ProviderManagerService(
                self.db,
                settings=self.settings,
                secret_store=self.secret_store,
            ).resolve_runtime_for_user(
                user_id=user_id,
                requested_provider="openai_whisper",
            )
        job_runner = self.job_runner
        app_env = self.settings.APP_ENV

        async def _work(job_db: Session, job_id: UUID) -> None:
            if provider_name == "mock" and app_env != "test" and not allow_mock_in_tests:
                raise ProviderConfigurationError(
                    "Audio stored securely, but live transcription requires "
                    "TRANSCRIPTION_PROVIDER=openai_whisper (with OPENAI_API_KEY) or "
                    "local_whisper. Mock transcription is disabled outside automated tests "
                    "to prevent fabricated transcripts.",
                    provider="mock",
                )

            job_runner.update_job_state(job_id, status="transcribing", progress=40)
            provider = registry.get_transcription(provider_name)
            resp = await provider.transcribe(
                TranscriptionRequest(audio_uri=stored_path, language=language)
            )
            segments = [
                TranscriptSegmentContract(
                    sequence_number=idx + 1,
                    start_time=seg.start_seconds,
                    end_time=max(seg.start_seconds, seg.end_seconds),
                    text=seg.text,
                )
                for idx, seg in enumerate(resp.segments)
                if seg.text.strip()
            ]
            if not segments and resp.text.strip():
                segments = [
                    TranscriptSegmentContract(
                        sequence_number=1,
                        start_time=0.0,
                        end_time=0.0,
                        text=resp.text.strip(),
                    )
                ]

            repo = SourceRepository(job_db)
            lec = repo.get_lecture_by_id(target_lecture_id)
            if lec is None:
                raise NotFoundError("Lecture was deleted during transcription.")
            repo.upsert_transcript(
                lec,
                language=resp.language,
                original_language=resp.language,
                source_method="audio_transcription",
                full_text=resp.text,
                status="completed",
                failure_reason=None,
                segments=segments,
            )

        background_tasks.add_task(
            self.job_runner.execute_job,
            job.id,
            _work,
            initial_status="transcribing",
        )
        return job

    def get_owned_transcript(self, *, lecture_id: UUID, user_id: UUID) -> Transcript:
        lecture = self.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        if lecture.transcript is None:
            raise NotFoundError("No transcript exists for this lecture yet.")
        return lecture.transcript

    def export_transcript(
        self,
        *,
        lecture_id: UUID,
        user_id: UUID,
        fmt: str,
    ) -> tuple[str, str, str]:
        """Return (content, media_type, download_filename)."""
        lecture = self.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        transcript = self.get_owned_transcript(lecture_id=lecture_id, user_id=user_id)
        if transcript.status != "completed":
            raise BadRequestError("Transcript is not complete and cannot be exported.")

        segments = [
            TranscriptSegmentContract(
                sequence_number=s.sequence_number,
                start_time=s.start_time,
                end_time=s.end_time,
                text=s.text,
            )
            for s in transcript.segments
        ]
        safe_id = lecture.youtube_video_id
        if fmt == "txt":
            return (
                format_transcript_txt(segments, transcript.full_text),
                "text/plain; charset=utf-8",
                f"{safe_id}.txt",
            )
        if fmt == "srt":
            return (
                format_transcript_srt(segments),
                "application/x-subrip; charset=utf-8",
                f"{safe_id}.srt",
            )
        if fmt == "vtt":
            return (
                format_transcript_vtt(segments),
                "text/vtt; charset=utf-8",
                f"{safe_id}.vtt",
            )
        raise BadRequestError("Unsupported export format. Choose txt, srt, or vtt.")

    def get_owned_job(self, *, job_id: UUID, user_id: UUID) -> ProcessingJob:
        job = self.job_repo.get_by_id(job_id)
        if job is None:
            raise NotFoundError("Processing job not found.")
        if job.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this job.")
        return job

    def retry_owned_job(
        self,
        *,
        job_id: UUID,
        user_id: UUID,
        background_tasks: BackgroundTasks,
    ) -> ProcessingJob:
        old_job = self.get_owned_job(job_id=job_id, user_id=user_id)
        if old_job.status != "failed":
            raise BadRequestError("Only failed jobs can be retried.")
        if old_job.lecture_id is None:
            raise BadRequestError("This job type cannot be retried.")

        if old_job.job_type == "transcript_acquire":
            return self.request_transcript_acquisition(
                user_id=user_id,
                lecture_id=old_job.lecture_id,
                language=None,
                background_tasks=background_tasks,
            )
        if old_job.job_type == "audio_transcribe":
            lecture = self.get_owned_lecture(lecture_id=old_job.lecture_id, user_id=user_id)
            if not lecture.uploaded_audio_path:
                raise BadRequestError("Original uploaded audio file is no longer available.")
            return self._enqueue_audio_transcription_job(
                user_id=user_id,
                lecture=lecture,
                stored_path=lecture.uploaded_audio_path,
                language=None,
                background_tasks=background_tasks,
            )
        raise BadRequestError(f"Unsupported retry for job type '{old_job.job_type}'.")
