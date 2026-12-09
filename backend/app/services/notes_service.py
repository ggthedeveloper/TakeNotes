"""Business service for Phase 4 Notes Generation, Editing, Versioning, and Coverage."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, BadRequestError, NotFoundError
from app.db.models.notes import NotesDocument, NotesDocumentVersion, NotesGenerationJob
from app.ingestion.cache import MetadataCache, get_metadata_cache
from app.jobs.runner import JobRunner
from app.notes.coverage import evaluate_notes_coverage
from app.notes.generator import NotesGenerationPipeline
from app.notes.math_verifier import verify_notes_document_math
from app.notes.playlist_notes import generate_playlist_notes
from app.notes.schemas import (
    CustomGenerationOptions,
    NotesCoverageReport,
    NotesGenerationMode,
)
from app.providers.exceptions import ProviderError, ProviderTransientError
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import SecretStore
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.notes_repository import NotesRepository
from app.repositories.source_repository import SourceRepository
from app.schemas.notes import (
    NotesGenerateRequest,
    NotesRegenerateRequest,
    NotesUpdateRequest,
)
from app.services.ingestion_service import IngestionService
from app.services.provider_manager_service import ProviderManagerService
from app.understanding.preprocessor import PreprocessedTranscript, preprocess_transcript_segments
from app.understanding.schemas import (
    LectureUnderstanding,
    OutputLanguage,
    PlaylistUnderstanding,
)


class NotesService:
    """Orchestrates notes generation jobs, versioned editing, and coverage validation."""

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
        self.repo = NotesRepository(db)
        self.analyses = AnalysisRepository(db)
        self.sources = SourceRepository(db)
        self._custom_registry_injected = provider_registry is not None
        self.secret_store = secret_store
        self.registry = provider_registry or ProviderRegistry(self.settings)
        self.cache = cache or get_metadata_cache()
        self.ingestion = IngestionService(
            db,
            session_factory=session_factory,
            settings=self.settings,
            provider_registry=provider_registry,
            secret_store=secret_store,
        )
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
            return provider_name, llm.resolve_model(requested_model), self.registry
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
        return provider_name, llm.resolve_model(resolved_model), runtime_registry

    def get_owned_document(self, *, document_id: UUID, user_id: UUID) -> NotesDocument:
        doc = self.repo.get_document(document_id)
        if doc is None:
            raise NotFoundError("Notes document not found.")
        if doc.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this notes document.")
        return doc

    def get_owned_job(self, *, job_id: UUID, user_id: UUID) -> NotesGenerationJob:
        job = self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Notes generation job not found.")
        if job.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this generation job.")
        return job

    def list_lecture_notes(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[NotesDocument], int]:
        self.ingestion.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        return self.repo.list_for_lecture(lecture_id, limit=limit, offset=offset)

    def list_user_notes(
        self,
        *,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[NotesDocument], int]:
        return self.repo.list_for_user(user_id, limit=limit, offset=offset)

    def list_source_notes(
        self,
        *,
        user_id: UUID,
        source_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[NotesDocument], int]:
        self.ingestion.get_owned_source(source_id=source_id, user_id=user_id)
        return self.repo.list_for_source(source_id, limit=limit, offset=offset)

    def start_lecture_notes(
        self,
        *,
        user_id: UUID,
        lecture_id: UUID,
        payload: NotesGenerateRequest,
        background_tasks: BackgroundTasks,
    ) -> tuple[NotesDocument, NotesGenerationJob]:
        lecture = self.ingestion.get_owned_lecture(lecture_id=lecture_id, user_id=user_id)
        analysis = self.analyses.get_latest_for_lecture(lecture.id, completed_only=True)
        if analysis is None or not analysis.structured_output:
            raise BadRequestError(
                "A completed Lecture Understanding analysis (Phase 3) is required before "
                "generating notes."
            )

        provider_name, resolved_model, runtime_registry = self._resolve_llm_runtime(
            user_id=user_id,
            requested_provider=payload.provider,
            requested_model=payload.model,
        )

        doc_title = payload.title or f"{lecture.title} — {payload.generation_mode.title()} Notes"
        document = self.repo.create_document(
            user_id=user_id,
            lecture_id=lecture.id,
            source_id=lecture.source_id,
            analysis_id=analysis.id,
            title=doc_title,
            generation_mode=payload.generation_mode,
            language=payload.language,
        )
        job = self.repo.create_job(
            user_id=user_id,
            document_id=document.id,
            provider=provider_name,
            model=resolved_model,
            dedup_key=f"notes:lecture:{lecture.id}:{payload.generation_mode}:{payload.language}",
            execution_mode=self.job_runner._execution_mode(),
            max_attempts=max(1, self.settings.ANALYSIS_MAX_RETRIES + 1),
        )

        self._schedule_lecture_generation(
            background_tasks=background_tasks,
            job_id=job.id,
            document_id=document.id,
            lecture_id=lecture.id,
            analysis_id=analysis.id,
            provider_name=provider_name,
            model_name=resolved_model,
            mode=payload.generation_mode,
            language=payload.language,
            custom_options=payload.custom_options,
            custom_title=payload.title,
            change_summary=f"Generated ({payload.generation_mode}, {payload.language})",
            registry=runtime_registry,
        )
        return document, job

    def start_playlist_notes(
        self,
        *,
        user_id: UUID,
        source_id: UUID,
        payload: NotesGenerateRequest,
        background_tasks: BackgroundTasks,
    ) -> tuple[NotesDocument, NotesGenerationJob]:
        source = self.ingestion.get_owned_source(source_id=source_id, user_id=user_id)
        lectures = sorted(source.lectures, key=lambda lec: lec.playlist_position)
        analyzed_ids: list[UUID] = []
        for lec in lectures:
            latest = self.analyses.get_latest_for_lecture(lec.id, completed_only=True)
            if latest is not None and latest.structured_output:
                analyzed_ids.append(lec.id)

        if not analyzed_ids:
            raise BadRequestError(
                "At least one lecture in this source must complete Phase 3 analysis before "
                "generating combined playlist notes."
            )

        provider_name, resolved_model, runtime_registry = self._resolve_llm_runtime(
            user_id=user_id,
            requested_provider=payload.provider,
            requested_model=payload.model,
        )

        base_title = source.title or "Playlist"
        doc_title = (
            payload.title or f"{base_title} — Playlist {payload.generation_mode.title()} Notes"
        )
        document = self.repo.create_document(
            user_id=user_id,
            source_id=source.id,
            title=doc_title,
            generation_mode=payload.generation_mode,
            language=payload.language,
        )
        job = self.repo.create_job(
            user_id=user_id,
            document_id=document.id,
            provider=provider_name,
            model=resolved_model,
            dedup_key=f"notes:source:{source.id}:{payload.generation_mode}:{payload.language}",
            execution_mode=self.job_runner._execution_mode(),
            max_attempts=max(1, self.settings.ANALYSIS_MAX_RETRIES + 1),
        )

        self._schedule_playlist_generation(
            background_tasks=background_tasks,
            job_id=job.id,
            document_id=document.id,
            source_id=source.id,
            playlist_title=base_title,
            provider_name=provider_name,
            model_name=resolved_model,
            mode=payload.generation_mode,
            language=payload.language,
            custom_options=payload.custom_options,
            custom_title=payload.title,
            change_summary=(
                f"Generated playlist notes ({payload.generation_mode}, {payload.language})"
            ),
            registry=runtime_registry,
        )
        return document, job

    def regenerate_notes(
        self,
        *,
        user_id: UUID,
        document_id: UUID,
        payload: NotesRegenerateRequest,
        background_tasks: BackgroundTasks,
    ) -> tuple[NotesDocument, NotesGenerationJob]:
        doc = self.get_owned_document(document_id=document_id, user_id=user_id)
        mode: NotesGenerationMode = payload.generation_mode or doc.generation_mode  # type: ignore[assignment]
        language: OutputLanguage = payload.language or doc.language  # type: ignore[assignment]
        provider_name, resolved_model, runtime_registry = self._resolve_llm_runtime(
            user_id=user_id,
            requested_provider=payload.provider,
            requested_model=payload.model,
        )

        doc.status = "pending"
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)

        job = self.repo.create_job(
            user_id=user_id,
            document_id=doc.id,
            provider=provider_name,
            model=resolved_model,
            dedup_key=f"notes:doc:{doc.id}:regen",
            execution_mode=self.job_runner._execution_mode(),
            max_attempts=max(1, self.settings.ANALYSIS_MAX_RETRIES + 1),
        )

        if doc.lecture_id is not None:
            analysis = self.analyses.get_latest_for_lecture(doc.lecture_id, completed_only=True)
            if analysis is None or not analysis.structured_output:
                raise BadRequestError("Completed Phase 3 lecture analysis is required.")
            self._schedule_lecture_generation(
                background_tasks=background_tasks,
                job_id=job.id,
                document_id=doc.id,
                lecture_id=doc.lecture_id,
                analysis_id=analysis.id,
                provider_name=provider_name,
                model_name=resolved_model,
                mode=mode,
                language=language,
                custom_options=payload.custom_options,
                custom_title=None,
                change_summary=f"Regenerated ({mode}, {language})",
                registry=runtime_registry,
            )
        elif doc.source_id is not None:
            source = self.ingestion.get_owned_source(source_id=doc.source_id, user_id=user_id)
            self._schedule_playlist_generation(
                background_tasks=background_tasks,
                job_id=job.id,
                document_id=doc.id,
                source_id=source.id,
                playlist_title=source.title or "Playlist",
                provider_name=provider_name,
                model_name=resolved_model,
                mode=mode,
                language=language,
                custom_options=payload.custom_options,
                custom_title=None,
                change_summary=f"Regenerated playlist notes ({mode}, {language})",
                registry=runtime_registry,
            )
        else:
            raise BadRequestError("Document is not linked to a lecture or playlist source.")

        return doc, job

    def update_document(
        self,
        *,
        user_id: UUID,
        document_id: UUID,
        payload: NotesUpdateRequest,
    ) -> NotesDocument:
        doc = self.get_owned_document(document_id=document_id, user_id=user_id)
        updated_model = payload.document_content.model_copy(update={"document_id": str(doc.id)})
        if payload.title:
            updated_model = updated_model.model_copy(update={"title": payload.title})

        updated_model, unverified_math = verify_notes_document_math(updated_model)

        understandings: list[LectureUnderstanding] = []
        if doc.lecture_id is not None:
            analysis = self.analyses.get_latest_for_lecture(doc.lecture_id, completed_only=True)
            if analysis and analysis.structured_output:
                understandings.append(
                    LectureUnderstanding.model_validate(analysis.structured_output)
                )
        elif doc.source_id is not None:
            source = self.sources.get_source_by_id(doc.source_id)
            if source is not None:
                for lec in sorted(source.lectures, key=lambda item: item.playlist_position):
                    latest = self.analyses.get_latest_for_lecture(lec.id, completed_only=True)
                    if latest and latest.structured_output:
                        understandings.append(
                            LectureUnderstanding.model_validate(latest.structured_output)
                        )

        if understandings:
            coverage = evaluate_notes_coverage(
                updated_model,
                understandings,
                unverified_math_count=unverified_math,
            )
            updated_model = updated_model.model_copy(update={"coverage_report": coverage})

        return self.repo.update_with_optimistic_lock(
            doc,
            expected_version=payload.expected_version,
            title=payload.title or updated_model.title,
            document_content=updated_model.model_dump(mode="json"),
            coverage_report=updated_model.coverage_report.model_dump(mode="json"),
            change_summary=payload.change_summary,
        )

    def list_versions(
        self, *, user_id: UUID, document_id: UUID
    ) -> list[NotesDocumentVersion]:
        self.get_owned_document(document_id=document_id, user_id=user_id)
        return self.repo.list_versions(document_id)

    def restore_version(
        self, *, user_id: UUID, document_id: UUID, version_number: int
    ) -> NotesDocument:
        doc = self.get_owned_document(document_id=document_id, user_id=user_id)
        return self.repo.restore_version(doc, target_version=version_number)

    def get_coverage_report(
        self, *, user_id: UUID, document_id: UUID
    ) -> NotesCoverageReport:
        doc = self.get_owned_document(document_id=document_id, user_id=user_id)
        if doc.coverage_report:
            return NotesCoverageReport.model_validate(doc.coverage_report)
        return NotesCoverageReport()

    def _schedule_lecture_generation(
        self,
        *,
        background_tasks: BackgroundTasks,
        job_id: UUID,
        document_id: UUID,
        lecture_id: UUID,
        analysis_id: UUID,
        provider_name: str,
        model_name: str,
        mode: NotesGenerationMode,
        language: OutputLanguage,
        custom_options: CustomGenerationOptions | None,
        custom_title: str | None,
        change_summary: str,
        registry: ProviderRegistry | None = None,
    ) -> None:
        session_factory = self.session_factory
        resolved_registry = registry or self.registry
        settings = self.settings
        cache = self.cache

        async def _execute() -> None:
            await self._run_with_retries(
                session_factory=session_factory,
                job_id=job_id,
                document_id=document_id,
                work_fn=lambda db, progress_cb: self._generate_lecture_job_body(
                    db=db,
                    document_id=document_id,
                    lecture_id=lecture_id,
                    analysis_id=analysis_id,
                    registry=resolved_registry,
                    settings=settings,
                    cache=cache,
                    provider_name=provider_name,
                    model_name=model_name,
                    mode=mode,
                    language=language,
                    custom_options=custom_options,
                    custom_title=custom_title,
                    change_summary=change_summary,
                    progress_cb=progress_cb,
                ),
            )

        background_tasks.add_task(_execute)

    def _schedule_playlist_generation(
        self,
        *,
        background_tasks: BackgroundTasks,
        job_id: UUID,
        document_id: UUID,
        source_id: UUID,
        playlist_title: str,
        provider_name: str,
        model_name: str,
        mode: NotesGenerationMode,
        language: OutputLanguage,
        custom_options: CustomGenerationOptions | None,
        custom_title: str | None,
        change_summary: str,
        registry: ProviderRegistry | None = None,
    ) -> None:
        session_factory = self.session_factory
        resolved_registry = registry or self.registry
        settings = self.settings
        cache = self.cache

        async def _execute() -> None:
            await self._run_with_retries(
                session_factory=session_factory,
                job_id=job_id,
                document_id=document_id,
                work_fn=lambda db, progress_cb: self._generate_playlist_job_body(
                    db=db,
                    document_id=document_id,
                    source_id=source_id,
                    playlist_title=playlist_title,
                    registry=resolved_registry,
                    settings=settings,
                    cache=cache,
                    provider_name=provider_name,
                    model_name=model_name,
                    mode=mode,
                    language=language,
                    custom_options=custom_options,
                    custom_title=custom_title,
                    change_summary=change_summary,
                    progress_cb=progress_cb,
                ),
            )

        background_tasks.add_task(_execute)

    async def _run_with_retries(
        self,
        *,
        session_factory: sessionmaker[Session],
        job_id: UUID,
        document_id: UUID,
        work_fn,
    ) -> None:
        with session_factory() as db:
            job = db.get(NotesGenerationJob, job_id)
            if job is None:
                return
            max_attempts = job.max_attempts

        attempt = 0
        backoff = 0.5
        while True:
            attempt += 1

            async def _on_progress(
                stage: str, progress: int, current_attempt: int = attempt
            ) -> None:
                with session_factory() as sdb:
                    j = sdb.get(NotesGenerationJob, job_id)
                    d = sdb.get(NotesDocument, document_id)
                    if j is not None:
                        j.status = stage
                        j.progress = max(0, min(100, progress))
                        j.attempts = current_attempt
                        sdb.add(j)
                    if d is not None:
                        d.status = stage
                        sdb.add(d)
                    sdb.commit()

            await _on_progress("preparing_outline", 10)
            try:
                with session_factory() as work_db:
                    usage_dict = await work_fn(work_db, _on_progress)
                with session_factory() as done_db:
                    j = done_db.get(NotesGenerationJob, job_id)
                    if j is not None:
                        j.status = "completed"
                        j.progress = 100
                        j.attempts = attempt
                        j.token_usage = usage_dict
                        j.completed_at = datetime.now(UTC)
                        done_db.add(j)
                        done_db.commit()
                return
            except ProviderTransientError as exc:
                if attempt < max_attempts:
                    await asyncio.sleep(backoff)
                    backoff *= 2
                    continue
                self._mark_job_failed(
                    session_factory=session_factory,
                    job_id=job_id,
                    document_id=document_id,
                    attempt=attempt,
                    error_code=type(exc).__name__.lower(),
                    error_message=exc.message,
                )
                return
            except ProviderError as exc:
                self._mark_job_failed(
                    session_factory=session_factory,
                    job_id=job_id,
                    document_id=document_id,
                    attempt=attempt,
                    error_code=type(exc).__name__.lower(),
                    error_message=exc.message,
                )
                return
            except Exception as exc:
                self._mark_job_failed(
                    session_factory=session_factory,
                    job_id=job_id,
                    document_id=document_id,
                    attempt=attempt,
                    error_code="notes_generation_failed",
                    error_message=str(exc),
                )
                return

    @staticmethod
    def _mark_job_failed(
        *,
        session_factory: sessionmaker[Session],
        job_id: UUID,
        document_id: UUID,
        attempt: int,
        error_code: str,
        error_message: str,
    ) -> None:
        with session_factory() as db:
            j = db.get(NotesGenerationJob, job_id)
            d = db.get(NotesDocument, document_id)
            if j is not None:
                j.status = "failed"
                j.attempts = attempt
                j.error_code = error_code[:64]
                j.error_message = error_message
                j.completed_at = datetime.now(UTC)
                db.add(j)
            if d is not None:
                d.status = "failed"
                db.add(d)
            db.commit()

    @staticmethod
    async def _generate_lecture_job_body(
        *,
        db: Session,
        document_id: UUID,
        lecture_id: UUID,
        analysis_id: UUID,
        registry: ProviderRegistry,
        settings: Settings,
        cache: MetadataCache,
        provider_name: str,
        model_name: str,
        mode: NotesGenerationMode,
        language: OutputLanguage,
        custom_options: CustomGenerationOptions | None,
        custom_title: str | None,
        change_summary: str,
        progress_cb,
    ) -> dict[str, int]:
        repo = NotesRepository(db)
        analyses = AnalysisRepository(db)
        sources = SourceRepository(db)

        doc = repo.get_document(document_id)
        analysis = analyses.get_analysis_by_id(analysis_id)
        lecture = sources.get_lecture_by_id(lecture_id)
        if doc is None or analysis is None or lecture is None or not analysis.structured_output:
            raise NotFoundError("Required lecture or Phase 3 analysis record no longer exists.")

        understanding = LectureUnderstanding.model_validate(analysis.structured_output)
        preprocessed: PreprocessedTranscript | None = None
        if lecture.transcript and lecture.transcript.segments:
            preprocessed = preprocess_transcript_segments(
                lecture_id=str(lecture.id),
                raw_segments=lecture.transcript.segments,
                declared_language=lecture.transcript.language,
            )

        llm = registry.get_llm(provider_name, model_name)
        pipeline = NotesGenerationPipeline(llm=llm, settings=settings, cache=cache)
        result = await pipeline.generate_for_lecture(
            understanding=understanding,
            mode=mode,
            language=language,
            custom_options=custom_options,
            analysis_id=str(analysis.id),
            preprocessed=preprocessed,
            progress_cb=progress_cb,
        )

        final_doc = result.document.model_copy(
            update={
                "document_id": str(doc.id),
                "source_id": str(lecture.source_id),
                **({"title": custom_title} if custom_title else {}),
            }
        )
        repo.save_generated_content(
            doc,
            title=final_doc.title,
            document_content=final_doc.model_dump(mode="json"),
            coverage_report=final_doc.coverage_report.model_dump(mode="json"),
            generation_mode=mode,
            language=language,
            change_summary=change_summary,
        )
        return {
            "prompt_tokens": result.token_usage.prompt_tokens,
            "completion_tokens": result.token_usage.completion_tokens,
            "total_tokens": result.token_usage.total_tokens,
        }

    @staticmethod
    async def _generate_playlist_job_body(
        *,
        db: Session,
        document_id: UUID,
        source_id: UUID,
        playlist_title: str,
        registry: ProviderRegistry,
        settings: Settings,
        cache: MetadataCache,
        provider_name: str,
        model_name: str,
        mode: NotesGenerationMode,
        language: OutputLanguage,
        custom_options: CustomGenerationOptions | None,
        custom_title: str | None,
        change_summary: str,
        progress_cb,
    ) -> dict[str, int]:
        repo = NotesRepository(db)
        analyses = AnalysisRepository(db)
        sources = SourceRepository(db)

        doc = repo.get_document(document_id)
        source = sources.get_source_by_id(source_id)
        if doc is None or source is None:
            raise NotFoundError("Source or notes document record no longer exists.")

        ordered_understandings: list[tuple[int, LectureUnderstanding]] = []
        preprocessed_map: dict[str, PreprocessedTranscript] = {}
        for lec in sorted(source.lectures, key=lambda item: item.playlist_position):
            latest = analyses.get_latest_for_lecture(lec.id, completed_only=True)
            if latest and latest.structured_output:
                ordered_understandings.append(
                    (
                        lec.playlist_position,
                        LectureUnderstanding.model_validate(latest.structured_output),
                    )
                )
                if lec.transcript and lec.transcript.segments:
                    preprocessed_map[str(lec.id)] = preprocess_transcript_segments(
                        lecture_id=str(lec.id),
                        raw_segments=lec.transcript.segments,
                        declared_language=lec.transcript.language,
                    )

        if not ordered_understandings:
            raise BadRequestError("No completed Phase 3 lecture analyses available for playlist.")

        playlist_analysis_row = analyses.get_latest_playlist_analysis(
            source.id, completed_only=True
        )
        playlist_understanding = (
            PlaylistUnderstanding.model_validate(playlist_analysis_row.structured_output)
            if playlist_analysis_row and playlist_analysis_row.structured_output
            else None
        )

        llm = registry.get_llm(provider_name, model_name)
        pipeline = NotesGenerationPipeline(llm=llm, settings=settings, cache=cache)
        result = await generate_playlist_notes(
            pipeline=pipeline,
            source_id=str(source.id),
            playlist_title=playlist_title,
            ordered_understandings=ordered_understandings,
            playlist_understanding=playlist_understanding,
            mode=mode,
            language=language,
            custom_options=custom_options,
            preprocessed_by_lecture=preprocessed_map,
            progress_cb=progress_cb,
        )

        final_doc = result.document.model_copy(
            update={
                "document_id": str(doc.id),
                **({"title": custom_title} if custom_title else {}),
            }
        )
        repo.save_generated_content(
            doc,
            title=final_doc.title,
            document_content=final_doc.model_dump(mode="json"),
            coverage_report=final_doc.coverage_report.model_dump(mode="json"),
            generation_mode=mode,
            language=language,
            change_summary=change_summary,
        )
        return {
            "prompt_tokens": result.token_usage.prompt_tokens,
            "completion_tokens": result.token_usage.completion_tokens,
            "total_tokens": result.token_usage.total_tokens,
        }
