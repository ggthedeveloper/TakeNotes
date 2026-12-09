"""Offline Demo seeding, idempotency, isolated reset, and guest demo session service."""

from __future__ import annotations

import logging
import secrets
import uuid
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import utc_now
from app.db.models.analysis import LectureAnalysis, PlaylistAnalysis
from app.db.models.export import DocumentExport
from app.db.models.lecture import Lecture
from app.db.models.notes import NotesDocument, NotesDocumentVersion
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.demo.fixtures import (
    DEMO_MODEL_ID,
    DEMO_PROJECT_DESCRIPTION,
    DEMO_PROJECT_KEY,
    DEMO_PROJECT_TITLE,
    DEMO_PROVIDER_ID,
    DEMO_SOURCE_URL,
    LECTURE_1_SEGMENTS,
    LECTURE_2_SEGMENTS,
    build_combined_playlist_notes,
    build_lecture_1_analysis,
    build_lecture_1_notes,
    build_lecture_2_analysis,
    build_lecture_2_notes,
    build_playlist_analysis,
)
from app.repositories.user_repository import UserRepository
from app.schemas.auth import UserResponse
from app.schemas.demo import (
    DemoLectureSummary,
    DemoSessionResponse,
    DemoWorkspaceResponse,
)
from app.schemas.project import ProjectResponse

logger = logging.getLogger(__name__)


def _coverage_summary(
    total_concepts: int, total_defs: int, total_examples: int, total_eqs: int
) -> dict[str, object]:
    return {
        "total_concepts": total_concepts,
        "covered_concepts": total_concepts,
        "total_definitions": total_defs,
        "covered_definitions": total_defs,
        "total_examples": total_examples,
        "covered_examples": total_examples,
        "total_equations": total_eqs,
        "covered_equations": total_eqs,
        "coverage_score": 1.0,
        "missing_concept_titles": [],
        "missing_definition_terms": [],
        "missing_example_titles": [],
        "missing_equation_descriptions": [],
        "invalid_reference_count": 0,
        "duplicate_block_count": 0,
        "unverified_math_count": 0,
        "warnings": [],
    }


class DemoService:
    """Manages per-user isolated DEMO workspaces and idempotent fixture seeding."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.users = UserRepository(db)

    def _find_demo_project(self, user_id: UUID) -> Project | None:
        stmt = (
            select(Project)
            .where(
                Project.user_id == user_id,
                Project.is_demo.is_(True),
                Project.demo_key == DEMO_PROJECT_KEY,
            )
            .order_by(Project.created_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def get_demo_workspace(self, *, user_id: UUID) -> DemoWorkspaceResponse:
        project = self._find_demo_project(user_id)
        if project is None:
            return DemoWorkspaceResponse(initialized=False)

        source = self.db.scalar(
            select(Source)
            .where(Source.project_id == project.id, Source.user_id == user_id)
            .order_by(Source.created_at.asc())
            .limit(1)
        )
        if source is None:
            return DemoWorkspaceResponse(
                initialized=False,
                project=ProjectResponse.model_validate(project),
            )

        playlist_analysis = self.db.scalar(
            select(PlaylistAnalysis)
            .where(PlaylistAnalysis.source_id == source.id, PlaylistAnalysis.user_id == user_id)
            .order_by(PlaylistAnalysis.analysis_version.desc())
            .limit(1)
        )
        combined_doc = self.db.scalar(
            select(NotesDocument)
            .where(
                NotesDocument.source_id == source.id,
                NotesDocument.lecture_id.is_(None),
                NotesDocument.user_id == user_id,
            )
            .order_by(NotesDocument.created_at.desc())
            .limit(1)
        )

        lectures = list(
            self.db.scalars(
                select(Lecture)
                .where(Lecture.source_id == source.id)
                .order_by(Lecture.playlist_position.asc())
            ).all()
        )
        lecture_summaries: list[DemoLectureSummary] = []
        for lec in lectures:
            analysis = self.db.scalar(
                select(LectureAnalysis)
                .where(LectureAnalysis.lecture_id == lec.id, LectureAnalysis.user_id == user_id)
                .order_by(LectureAnalysis.analysis_version.desc())
                .limit(1)
            )
            notes_doc = self.db.scalar(
                select(NotesDocument)
                .where(NotesDocument.lecture_id == lec.id, NotesDocument.user_id == user_id)
                .order_by(NotesDocument.created_at.desc())
                .limit(1)
            )
            lecture_summaries.append(
                DemoLectureSummary(
                    id=lec.id,
                    title=lec.title,
                    playlist_position=lec.playlist_position,
                    duration_seconds=lec.duration_seconds,
                    analysis_id=analysis.id if analysis else None,
                    notes_document_id=notes_doc.id if notes_doc else None,
                )
            )

        return DemoWorkspaceResponse(
            initialized=True,
            project=ProjectResponse.model_validate(project),
            source_id=source.id,
            playlist_analysis_id=playlist_analysis.id if playlist_analysis else None,
            combined_notes_document_id=combined_doc.id if combined_doc else None,
            lectures=lecture_summaries,
            seeded_at=project.created_at,
        )

    def initialize_demo(
        self,
        *,
        user_id: UUID,
        preferred_language: str = "en",
    ) -> DemoWorkspaceResponse:
        existing = self._find_demo_project(user_id)
        if existing is not None:
            workspace = self.get_demo_workspace(user_id=user_id)
            if workspace.initialized and len(workspace.lectures) >= 2:
                return workspace

        lang = preferred_language if preferred_language in {"en", "hi", "hinglish"} else "en"
        now = utc_now()

        project = existing
        if project is None:
            project = Project(
                id=uuid.uuid4(),
                user_id=user_id,
                title=DEMO_PROJECT_TITLE,
                description=DEMO_PROJECT_DESCRIPTION,
                status="ready",
                source_type="playlist",
                source_url=DEMO_SOURCE_URL,
                is_demo=True,
                demo_key=DEMO_PROJECT_KEY,
            )
            self.db.add(project)
            self.db.flush()

        source = Source(
            id=uuid.uuid4(),
            project_id=project.id,
            user_id=user_id,
            source_type="playlist",
            source_url=DEMO_SOURCE_URL,
            original_url=DEMO_SOURCE_URL,
            youtube_playlist_id="PLDemoLinearAlgebraSeries",
            title=DEMO_PROJECT_TITLE,
            description=DEMO_PROJECT_DESCRIPTION,
            channel_name="TakeNotes Offline Demo",
            channel_id="UC_DEMO_LINEAR_ALGEBRA",
            total_videos=2,
        )
        self.db.add(source)
        self.db.flush()

        # Seed Lecture 1 & Lecture 2
        lec1 = Lecture(
            id=uuid.uuid4(),
            source_id=source.id,
            youtube_video_id="demo_la_lec1",
            title="Lecture 1: Vector Spaces, Subspaces, Linear Independence & Basis",
            description=(
                "Deterministic offline sample covering vector spaces, subspaces, "
                "linear independence, basis, and dimension."
            ),
            channel_name="TakeNotes Offline Demo",
            duration_seconds=2520,
            original_url="https://www.youtube.com/watch?v=demo_la_lec1",
            playlist_position=1,
            availability_status="available",
            processing_status="completed",
            is_selected=True,
        )
        lec2 = Lecture(
            id=uuid.uuid4(),
            source_id=source.id,
            youtube_video_id="demo_la_lec2",
            title=(
                "Lecture 2: Eigenvalues, Eigenvectors, Characteristic Equation "
                "& Matrix Transformations"
            ),
            description=(
                "Deterministic offline sample covering matrix transformations, "
                "eigenvalues, eigenvectors, and diagonalization."
            ),
            channel_name="TakeNotes Offline Demo",
            duration_seconds=2760,
            original_url="https://www.youtube.com/watch?v=demo_la_lec2",
            playlist_position=2,
            availability_status="available",
            processing_status="completed",
            is_selected=True,
        )
        self.db.add_all([lec1, lec2])
        self.db.flush()

        def _seed_transcript(
            lec: Lecture, raw_segments: list[tuple[float, float, str]]
        ) -> list[str]:
            full_text = " ".join(text for _, _, text in raw_segments)
            tr = Transcript(
                id=uuid.uuid4(),
                lecture_id=lec.id,
                language="en",
                original_language="en",
                source_method="demo_fixture",
                full_text=full_text,
                status="completed",
            )
            self.db.add(tr)
            self.db.flush()

            seg_ids: list[str] = []
            for idx, (start_t, end_t, txt) in enumerate(raw_segments, start=1):
                seg = TranscriptSegment(
                    id=uuid.uuid4(),
                    transcript_id=tr.id,
                    sequence_number=idx,
                    start_time=start_t,
                    end_time=end_t,
                    text=txt,
                )
                self.db.add(seg)
                seg_ids.append(str(seg.id))
            self.db.flush()
            return seg_ids

        l1_seg_ids = _seed_transcript(lec1, LECTURE_1_SEGMENTS)
        l2_seg_ids = _seed_transcript(lec2, LECTURE_2_SEGMENTS)

        # Seed Lecture Analyses
        l1_analysis = LectureAnalysis(
            id=uuid.uuid4(),
            lecture_id=lec1.id,
            user_id=user_id,
            provider=DEMO_PROVIDER_ID,
            model=DEMO_MODEL_ID,
            output_language=lang,
            analysis_depth="standard",
            analysis_version=1,
            status="completed",
            config_metadata={"is_demo_fixture": True},
            structured_output=build_lecture_1_analysis(str(lec1.id), l1_seg_ids, lang),
            token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            completed_at=now,
        )
        l2_analysis = LectureAnalysis(
            id=uuid.uuid4(),
            lecture_id=lec2.id,
            user_id=user_id,
            provider=DEMO_PROVIDER_ID,
            model=DEMO_MODEL_ID,
            output_language=lang,
            analysis_depth="standard",
            analysis_version=1,
            status="completed",
            config_metadata={"is_demo_fixture": True},
            structured_output=build_lecture_2_analysis(str(lec2.id), l2_seg_ids, lang),
            token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            completed_at=now,
        )
        playlist_analysis = PlaylistAnalysis(
            id=uuid.uuid4(),
            source_id=source.id,
            user_id=user_id,
            provider=DEMO_PROVIDER_ID,
            model=DEMO_MODEL_ID,
            output_language=lang,
            analysis_version=1,
            status="completed",
            structured_output=build_playlist_analysis(
                source_id=str(source.id),
                lecture1_id=str(lec1.id),
                lecture2_id=str(lec2.id),
                output_language=lang,
            ),
            token_usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            completed_at=now,
        )
        self.db.add_all([l1_analysis, l2_analysis, playlist_analysis])
        self.db.flush()

        # Seed Notes Documents + Version 1 snapshots
        def _seed_notes_doc(
            *,
            lecture_id: UUID | None,
            analysis_id: UUID | None,
            mode: str,
            content: dict[str, object],
            cov: dict[str, object],
        ) -> NotesDocument:
            doc_id = uuid.uuid4()
            content_with_id = {**content, "document_id": str(doc_id)}
            doc = NotesDocument(
                id=doc_id,
                user_id=user_id,
                lecture_id=lecture_id,
                source_id=source.id,
                analysis_id=analysis_id,
                title=str(content["title"]),
                generation_mode=mode,
                language=lang,
                status="completed",
                document_content=content_with_id,
                coverage_report=cov,
                version=1,
            )
            ver = NotesDocumentVersion(
                id=uuid.uuid4(),
                document_id=doc_id,
                version_number=1,
                change_summary="Seeded offline demo fixture",
                document_content=content_with_id,
                coverage_report=cov,
            )
            self.db.add(doc)
            self.db.add(ver)
            return doc

        _seed_notes_doc(
            lecture_id=lec1.id,
            analysis_id=l1_analysis.id,
            mode="detailed",
            content=build_lecture_1_notes(
                lecture_id=str(lec1.id),
                source_id=str(source.id),
                analysis_id=str(l1_analysis.id),
                seg_ids=l1_seg_ids,
                language=lang,
            ),
            cov=_coverage_summary(4, 2, 2, 1),
        )
        _seed_notes_doc(
            lecture_id=lec2.id,
            analysis_id=l2_analysis.id,
            mode="professor",
            content=build_lecture_2_notes(
                lecture_id=str(lec2.id),
                source_id=str(source.id),
                analysis_id=str(l2_analysis.id),
                seg_ids=l2_seg_ids,
                language=lang,
            ),
            cov=_coverage_summary(4, 2, 2, 1),
        )
        _seed_notes_doc(
            lecture_id=None,
            analysis_id=None,
            mode="detailed",
            content=build_combined_playlist_notes(
                source_id=str(source.id),
                lecture1_id=str(lec1.id),
                lecture2_id=str(lec2.id),
                lec1_seg_ids=l1_seg_ids,
                lec2_seg_ids=l2_seg_ids,
                language=lang,
            ),
            cov=_coverage_summary(8, 4, 4, 2),
        )

        self.db.commit()
        return self.get_demo_workspace(user_id=user_id)

    def reset_demo(
        self,
        *,
        user_id: UUID,
        preferred_language: str = "en",
    ) -> DemoWorkspaceResponse:
        """Delete ONLY demo-owned projects and exports for user_id, never real projects."""
        demo_projects = list(
            self.db.scalars(
                select(Project).where(Project.user_id == user_id, Project.is_demo.is_(True))
            ).all()
        )
        if demo_projects:
            demo_proj_ids = [p.id for p in demo_projects]
            demo_sources = list(
                self.db.scalars(
                    select(Source).where(
                        Source.user_id == user_id,
                        Source.project_id.in_(demo_proj_ids),
                    )
                ).all()
            )
            demo_source_ids = [s.id for s in demo_sources]
            if demo_source_ids:
                demo_doc_ids = list(
                    self.db.scalars(
                        select(NotesDocument.id).where(
                            NotesDocument.user_id == user_id,
                            NotesDocument.source_id.in_(demo_source_ids),
                        )
                    ).all()
                )
                if demo_doc_ids:
                    exports = list(
                        self.db.scalars(
                            select(DocumentExport).where(
                                DocumentExport.user_id == user_id,
                                DocumentExport.document_id.in_(demo_doc_ids),
                            )
                        ).all()
                    )
                    exports_root = Path(self.settings.EXPORTS_STORAGE_DIR).resolve()
                    for exp in exports:
                        if exp.storage_path:
                            candidate = (exports_root / exp.storage_path).resolve()
                            if candidate.is_file() and exports_root in candidate.parents:
                                try:
                                    candidate.unlink()
                                except OSError:
                                    logger.debug("Could not unlink demo export file during reset.")
                        self.db.delete(exp)
                    self.db.flush()

            for proj in demo_projects:
                self.db.delete(proj)
            self.db.commit()

        return self.initialize_demo(user_id=user_id, preferred_language=preferred_language)

    def create_guest_demo_session(self) -> DemoSessionResponse:
        """Create an isolated local demo user, seed their DEMO workspace, and issue JWT."""
        suffix = uuid.uuid4().hex[:12]
        demo_email = f"demo.{suffix}@demo.example.com"
        random_pw = secrets.token_urlsafe(32)
        user = self.users.create(
            name="Demo Learner",
            email=demo_email,
            hashed_password=hash_password(random_pw),
            preferred_language="en",
            onboarding_status="completed",
            onboarding_step=4,
            onboarding_completed_at=utc_now(),
        )
        demo = self.initialize_demo(user_id=user.id, preferred_language="en")
        token, expires_in = create_access_token(user.id, settings=self.settings)
        return DemoSessionResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
            demo=demo,
        )
