"""Persistence repository for Handwriting Profiles, Glyphs, Versions, Jobs, and Renders."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.handwriting import (
    HandwritingGlyph,
    HandwritingJob,
    HandwritingProfile,
    HandwritingProfileVersion,
    HandwrittenRender,
)


class HandwritingRepository:
    """Encapsulates Phase 5 SQLAlchemy CRUD and version history."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_profile(
        self,
        *,
        user_id: UUID,
        profile_name: str,
        language: str,
    ) -> HandwritingProfile:
        profile = HandwritingProfile(
            user_id=user_id,
            profile_name=profile_name.strip()[:160],
            language=language,
            generation_status="draft",
            glyph_coverage={
                "expected_count": 0,
                "extracted_count": 0,
                "verified_count": 0,
                "coverage_ratio": 0.0,
                "missing_characters": [],
                "sample_quality_score": 0.0,
                "warnings": [],
            },
            current_version=0,
            is_approved=False,
        )
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return profile

    def get_profile(self, profile_id: UUID) -> HandwritingProfile | None:
        return self.db.scalars(
            select(HandwritingProfile)
            .where(HandwritingProfile.id == profile_id)
            .execution_options(populate_existing=True)
        ).first()

    def list_profiles(
        self,
        user_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[HandwritingProfile], int]:
        total = int(
            self.db.scalar(
                select(func.count())
                .select_from(HandwritingProfile)
                .where(HandwritingProfile.user_id == user_id)
            )
            or 0
        )
        items = list(
            self.db.scalars(
                select(HandwritingProfile)
                .where(HandwritingProfile.user_id == user_id)
                .order_by(HandwritingProfile.updated_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total

    def delete_profile(self, profile: HandwritingProfile) -> None:
        self.db.delete(profile)
        self.db.commit()

    def add_glyphs(
        self,
        profile_id: UUID,
        items: list[dict[str, Any]],
    ) -> list[HandwritingGlyph]:
        created: list[HandwritingGlyph] = []
        for entry in items:
            glyph = HandwritingGlyph(
                profile_id=profile_id,
                character=str(entry["character"]),
                variant_index=int(entry.get("variant_index", 1)),
                glyph_file_path=str(entry["glyph_file_path"]),
                bbox=dict(entry.get("bbox", {})),
                confidence=float(entry.get("confidence", 0.0)),
                is_verified=bool(entry.get("is_verified", False)),
            )
            self.db.add(glyph)
            created.append(glyph)
        self.db.commit()
        for g in created:
            self.db.refresh(g)
        return created

    def get_glyph(self, glyph_id: UUID) -> HandwritingGlyph | None:
        return self.db.get(HandwritingGlyph, glyph_id)

    def list_glyphs(self, profile_id: UUID) -> list[HandwritingGlyph]:
        return list(
            self.db.scalars(
                select(HandwritingGlyph)
                .where(HandwritingGlyph.profile_id == profile_id)
                .order_by(HandwritingGlyph.created_at.asc(), HandwritingGlyph.variant_index.asc())
            ).all()
        )

    def add_profile_version(
        self,
        profile: HandwritingProfile,
        *,
        font_file_path: str,
        glyph_coverage: dict[str, Any],
        preview_image: str | None,
    ) -> HandwritingProfileVersion:
        next_ver = profile.current_version + 1
        version = HandwritingProfileVersion(
            profile_id=profile.id,
            version_number=next_ver,
            font_file_path=font_file_path,
            glyph_coverage=glyph_coverage,
            preview_image=preview_image,
        )
        profile.current_version = next_ver
        profile.font_file_path = font_file_path
        profile.glyph_coverage = glyph_coverage
        profile.preview_image = preview_image
        profile.generation_status = "completed"
        self.db.add(version)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(version)
        self.db.refresh(profile)
        return version

    def list_versions(self, profile_id: UUID) -> list[HandwritingProfileVersion]:
        return list(
            self.db.scalars(
                select(HandwritingProfileVersion)
                .where(HandwritingProfileVersion.profile_id == profile_id)
                .order_by(HandwritingProfileVersion.version_number.desc())
            ).all()
        )

    def create_render(
        self,
        *,
        user_id: UUID,
        document_id: UUID,
        profile_id: UUID | None,
        font_id: str,
        render_config: dict[str, Any],
    ) -> HandwrittenRender:
        render = HandwrittenRender(
            user_id=user_id,
            document_id=document_id,
            profile_id=profile_id,
            font_id=font_id,
            status="pending",
            page_count=0,
            render_config=render_config,
            page_files=[],
            svg_files=[],
            fallback_report={},
        )
        self.db.add(render)
        self.db.commit()
        self.db.refresh(render)
        return render

    def get_render(self, render_id: UUID) -> HandwrittenRender | None:
        return self.db.scalars(
            select(HandwrittenRender)
            .where(HandwrittenRender.id == render_id)
            .execution_options(populate_existing=True)
        ).first()

    def list_renders_for_document(
        self, document_id: UUID, user_id: UUID
    ) -> list[HandwrittenRender]:
        return list(
            self.db.scalars(
                select(HandwrittenRender)
                .where(
                    HandwrittenRender.document_id == document_id,
                    HandwrittenRender.user_id == user_id,
                )
                .order_by(HandwrittenRender.created_at.desc())
                .execution_options(populate_existing=True)
            ).all()
        )

    def create_job(
        self,
        *,
        user_id: UUID,
        job_type: str,
        execution_mode: str,
        profile_id: UUID | None = None,
        document_id: UUID | None = None,
        render_id: UUID | None = None,
    ) -> HandwritingJob:
        job = HandwritingJob(
            user_id=user_id,
            profile_id=profile_id,
            document_id=document_id,
            render_id=render_id,
            job_type=job_type,
            status="pending",
            progress=0,
            execution_mode=execution_mode,
            result_metadata={},
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def get_job(self, job_id: UUID) -> HandwritingJob | None:
        return self.db.scalars(
            select(HandwritingJob)
            .where(HandwritingJob.id == job_id)
            .execution_options(populate_existing=True)
        ).first()

    def update_job_state(
        self,
        job: HandwritingJob,
        *,
        status: str,
        progress: int,
        error_code: str | None = None,
        error_message: str | None = None,
        result_metadata: dict[str, Any] | None = None,
        completed: bool = False,
    ) -> HandwritingJob:
        job.status = status
        job.progress = max(0, min(100, progress))
        if error_code is not None:
            job.error_code = error_code
        if error_message is not None:
            job.error_message = error_message
        if result_metadata is not None:
            job.result_metadata = result_metadata
        if completed:
            job.completed_at = datetime.now(UTC)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job
