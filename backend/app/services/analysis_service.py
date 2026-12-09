"""Business service for Phase 3 Lecture & Playlist Understanding."""

from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, BadRequestError, NotFoundError
from app.db.models.analysis import LectureAnalysis, PlaylistAnalysis
from app.db.models.processing_job import ProcessingJob
from app.ingestion.cache import MetadataCache, get_metadata_cache
from app.jobs.runner import JobRunner
from app.providers.exceptions import ProviderError
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import SecretStore
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.source_repository import SourceRepository
from app.schemas.analysis import LectureAnalyzeRequest, PlaylistAnalyzeRequest
from app.services.ingestion_service import IngestionService
from app.services.provider_manager_service import ProviderManagerService
from app.understanding.chunker import TranscriptChunk
from app.understanding.pipeline import LectureUnderstandingPipeline
from app.understanding.playlist_analyzer import aggregate_playlist_understanding
from app.understanding.preprocessor import preprocess_transcript_segments
from app.understanding.schemas import LectureUnderstanding, Pass3ChunkExtraction


class AnalysisService:
    """Orchestrates lecture understanding, versioned persistence, and playlist aggregation."""

    def __init__(
        self,
        db: Session,
        *,
        session_factory: sessionmaker[Session],
        settings: Settings | None = None,
        provider_registry: ProviderRegistry | None = None,
        secret_store: SecretStore | None = None,
        cache: MetadataCache | None = None,
    ) -> None:
        self.db = db
        self.session_factory = session_factory
        self.settings = settings or get_settings()
        self.repo = AnalysisRepository(db)
        self.sources = SourceRepository(db)
        self._custom_registry_injected = provider_registry is not None
        self.secret_store = secret_store
        self.ingestion = IngestionService(
            db,
            session_factory=session_factory,
            settings=self.settings,
            provider_registry=provider_registry,
            secret_store=secret_store,
        )
        self.registry = provider_registry or ProviderRegistry(self.settings)
        self.cache = cache or get_metadata_cache()
        self.job_runner = JobRunner(session_factory=session_factory, settings=self.settings)

    def _resolve_llm_runtime(
        self,
        *,
        user_id: UUID,
        requested_provider: str | None,
        requested_model: str | None,
    ) -> tuple[str, str, ProviderRegistry]:
        if self._custom_registry_injected:
            provider_name = requested_provider or self.settings.AI_DEFAULT_PROVIDER
            llm = self.registry.get_llm(provider_name, requested_model)
            return provider_name, llm.default_model, self.registry
        provider_name, resolved_model, runtime_registry = ProviderManagerService(
            self.db,
            settings=self.settings,
            secret_store=self.secret_store,
        ).resolve_runtime_for_user(
            user_id=user_id,
            requested_provider=requested_provider,
            requested_model=requested_model,
        )
        llm = runtime_registry.get_llm(provider_name, resolved_model)
        return provider_name, llm.default_model, runtime_registry

    def start_lecture_analysis(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        payload: LectureAnalyzeRequest,
        background_tasks: BackgroundTasks,
    ) -> tuple[LectureAnalysis, ProcessingJob]:
        lecture = self.ingestion.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        if lecture.transcript is None or lecture.transcript.status != "completed":
            raise BadRequestError(
                "A completed transcript is required before running Lecture Understanding analysis."
            )
        if not lecture.transcript.segments:
            raise BadRequestError("Transcript has no segments available for analysis.")

        provider_name, resolved_model, registry = self._resolve_llm_runtime(
            user_id=user_id,
            requested_provider=payload.provider,
            requested_model=payload.model,
        )

        max_chunk_tokens = payload.max_chunk_tokens or self.settings.ANALYSIS_MAX_CHUNK_TOKENS
        overlap_tokens = (
            payload.overlap_tokens
            if payload.overlap_tokens is not None
            else self.settings.ANALYSIS_CHUNK_OVERLAP_TOKENS
        )
        max_retries = (
            payload.max_retries
            if payload.max_retries is not None
            else self.settings.ANALYSIS_MAX_RETRIES
        )

        job = self.job_runner.enqueue_or_reject_duplicate(
            self.db,
            user_id=user_id,
            source_id=lecture.source_id,
            lecture_id=lecture.id,
            job_type="lecture_analysis",
            dedup_key=f"analysis:lecture:{lecture.id}",
            max_attempts=max(1, max_retries + 1),
        )

        analysis = self.repo.create_lecture_analysis(
            lecture_id=lecture.id,
            user_id=user_id,
            provider=provider_name,
            model=resolved_model,
            output_language=payload.output_language,
            analysis_depth=payload.analysis_depth,
            config_metadata={
                "max_chunk_tokens": max_chunk_tokens,
                "overlap_tokens": overlap_tokens,
                "max_concurrency": self.settings.ANALYSIS_MAX_CONCURRENCY,
                "max_retries": max_retries,
            },
        )

        analysis_id = analysis.id
        lecture_title = lecture.title
        declared_lang = lecture.transcript.language
        output_language = payload.output_language
        analysis_depth = payload.analysis_depth
        max_concurrency = self.settings.ANALYSIS_MAX_CONCURRENCY
        cache_ttl = self.settings.ANALYSIS_CACHE_TTL_SECONDS
        cache = self.cache
        job_runner = self.job_runner

        async def _work(job_db: Session, job_id: UUID) -> None:
            repo = AnalysisRepository(job_db)
            src_repo = SourceRepository(job_db)
            analysis_row = repo.get_analysis_by_id(analysis_id)
            lec = src_repo.get_lecture_by_id(lecture_id)
            if analysis_row is None or lec is None or lec.transcript is None:
                raise NotFoundError("Lecture or analysis record no longer exists.")

            def _on_stage(stage: str, progress: int) -> None:
                job_runner.update_job_state(job_id, status=stage, progress=progress)
                with self.session_factory() as sdb:
                    row = sdb.get(LectureAnalysis, analysis_id)
                    if row is not None:
                        row.status = stage
                        sdb.add(row)
                        sdb.commit()

            def _on_chunk_complete(
                chunk: TranscriptChunk,
                extraction: Pass3ChunkExtraction,
            ) -> None:
                with self.session_factory() as sdb:
                    AnalysisRepository(sdb).save_chunk_result(
                        analysis_id=analysis_id,
                        sequence_number=chunk.sequence_number,
                        start_time=chunk.start_time,
                        end_time=chunk.end_time,
                        estimated_tokens=chunk.estimated_tokens,
                        segment_ids=chunk.segment_ids,
                        structured_output=extraction.model_dump(mode="json"),
                    )

            try:
                _on_stage("preprocessing", 15)
                preprocessed = preprocess_transcript_segments(
                    lecture_id=str(lec.id),
                    raw_segments=lec.transcript.segments,
                    declared_language=declared_lang,
                )

                pipeline = LectureUnderstandingPipeline(
                    llm=registry.get_llm(provider_name, resolved_model),
                    cache=cache,
                    max_chunk_tokens=max_chunk_tokens,
                    overlap_tokens=overlap_tokens,
                    max_concurrency=max_concurrency,
                    cache_ttl_seconds=cache_ttl,
                )
                understanding, _, usage = await pipeline.run(
                    lecture_id=str(lec.id),
                    lecture_title=lecture_title,
                    preprocessed=preprocessed,
                    output_language=output_language,
                    analysis_depth=analysis_depth,
                    on_stage=_on_stage,
                    on_chunk_complete=_on_chunk_complete,
                )
                repo.complete_lecture_analysis(
                    analysis_row,
                    structured_output=understanding.model_dump(mode="json"),
                    token_usage=usage,
                )
            except ProviderError as exc:
                repo.fail_lecture_analysis(
                    analysis_row,
                    error_code=type(exc).__name__.lower(),
                    error_message=exc.message,
                )
                raise
            except Exception as exc:
                repo.fail_lecture_analysis(
                    analysis_row,
                    error_code="analysis_failed",
                    error_message=str(exc),
                )
                raise

        background_tasks.add_task(
            self.job_runner.execute_job,
            job.id,
            _work,
            initial_status="preprocessing",
        )
        return analysis, job

    def get_latest_lecture_analysis(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
    ) -> LectureAnalysis:
        self.ingestion.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        analysis = self.repo.get_latest_for_lecture(lecture_id, completed_only=False)
        if analysis is None:
            raise NotFoundError("No lecture analysis exists for this lecture yet.")
        return analysis

    def get_lecture_analysis_history(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[LectureAnalysis], int]:
        self.ingestion.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        return self.repo.list_history_for_lecture(lecture_id, limit=limit, offset=offset)

    def retry_lecture_analysis(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        background_tasks: BackgroundTasks,
    ) -> tuple[LectureAnalysis, ProcessingJob]:
        latest = self.get_latest_lecture_analysis(user_id=user_id, lecture_id=lecture_id)
        if latest.status != "failed":
            raise BadRequestError("Only a failed lecture analysis can be retried.")
        cfg = latest.config_metadata or {}
        req = LectureAnalyzeRequest(
            provider=latest.provider,
            model=latest.model,
            output_language=latest.output_language,  # type: ignore[arg-type]
            analysis_depth=latest.analysis_depth,  # type: ignore[arg-type]
            max_chunk_tokens=cfg.get("max_chunk_tokens"),
            overlap_tokens=cfg.get("overlap_tokens"),
            max_retries=cfg.get("max_retries"),
        )
        return self.start_lecture_analysis(
            user_id=user_id,
            lecture_id=lecture_id,
            payload=req,
            background_tasks=background_tasks,
        )

    def get_owned_analysis(self, *, user_id: UUID, analysis_id: UUID) -> LectureAnalysis:
        analysis = self.repo.get_analysis_by_id(analysis_id)
        if analysis is None:
            raise NotFoundError("Analysis not found.")
        if analysis.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this analysis.")
        return analysis

    def start_playlist_analysis(
        self,
        *,
        user_id: UUID,
        source_id: UUID,
        payload: PlaylistAnalyzeRequest,
        background_tasks: BackgroundTasks,
    ) -> tuple[PlaylistAnalysis, ProcessingJob]:
        source = self.ingestion.get_owned_source(source_id=source_id, user_id=user_id)
        completed_pairs: list[tuple[int, LectureUnderstanding]] = []
        for lecture in sorted(source.lectures, key=lambda lec: lec.playlist_position):
            if not lecture.is_selected:
                continue
            latest = self.repo.get_latest_for_lecture(lecture.id, completed_only=True)
            if latest is not None and latest.structured_output:
                completed_pairs.append(
                    (
                        lecture.playlist_position,
                        LectureUnderstanding.model_validate(latest.structured_output),
                    )
                )

        if not completed_pairs:
            raise BadRequestError(
                "At least one selected lecture must have a completed Lecture Analysis before "
                "running Playlist Analysis."
            )

        provider_name, resolved_model, registry = self._resolve_llm_runtime(
            user_id=user_id,
            requested_provider=payload.provider,
            requested_model=payload.model,
        )

        job = self.job_runner.enqueue_or_reject_duplicate(
            self.db,
            user_id=user_id,
            source_id=source.id,
            lecture_id=None,
            job_type="playlist_analysis",
            dedup_key=f"analysis:playlist:{source.id}",
        )

        pl_analysis = self.repo.create_playlist_analysis(
            source_id=source.id,
            user_id=user_id,
            provider=provider_name,
            model=resolved_model,
            output_language=payload.output_language,
        )

        pl_analysis_id = pl_analysis.id
        playlist_title = source.title
        output_language = payload.output_language
        job_runner = self.job_runner

        async def _work(job_db: Session, job_id: UUID) -> None:
            repo = AnalysisRepository(job_db)
            row = job_db.get(PlaylistAnalysis, pl_analysis_id)
            if row is None:
                raise NotFoundError("Playlist analysis record missing.")

            job_runner.update_job_state(job_id, status="reconciling", progress=50)
            try:
                playlist_output = aggregate_playlist_understanding(
                    source_id=str(source_id),
                    playlist_title=playlist_title,
                    output_language=output_language,
                    ordered_lectures=completed_pairs,
                )
                repo.complete_playlist_analysis(
                    row,
                    structured_output=playlist_output.model_dump(mode="json"),
                    token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                )
            except Exception as exc:
                repo.fail_playlist_analysis(
                    row,
                    error_code="playlist_analysis_failed",
                    error_message=str(exc),
                )
                raise

        background_tasks.add_task(
            self.job_runner.execute_job,
            job.id,
            _work,
            initial_status="reconciling",
        )
        return pl_analysis, job

    def get_latest_playlist_analysis(
        self,
        *,
        user_id: UUID,
        source_id: UUID,
    ) -> PlaylistAnalysis:
        self.ingestion.get_owned_source(source_id=source_id, user_id=user_id)
        analysis = self.repo.get_latest_playlist_analysis(source_id, completed_only=False)
        if analysis is None:
            raise NotFoundError("No playlist analysis exists for this source yet.")
        return analysis
