"""Persistence repository for LectureAnalysis, AnalysisChunk, and PlaylistAnalysis."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models.analysis import AnalysisChunk, LectureAnalysis, PlaylistAnalysis


class AnalysisRepository:
    """Encapsulates SQLAlchemy persistence for Phase 3 analysis records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_analysis_by_id(self, analysis_id: UUID) -> LectureAnalysis | None:
        return self.db.get(LectureAnalysis, analysis_id)

    def get_latest_for_lecture(
        self,
        lecture_id: UUID,
        *,
        completed_only: bool = False,
    ) -> LectureAnalysis | None:
        stmt = select(LectureAnalysis).where(LectureAnalysis.lecture_id == lecture_id)
        if completed_only:
            stmt = stmt.where(LectureAnalysis.status == "completed")
        stmt = stmt.order_by(desc(LectureAnalysis.analysis_version)).limit(1)
        return self.db.scalar(stmt)

    def list_history_for_lecture(
        self,
        lecture_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[LectureAnalysis], int]:
        count_stmt = (
            select(func.count())
            .select_from(LectureAnalysis)
            .where(LectureAnalysis.lecture_id == lecture_id)
        )
        total = int(self.db.scalar(count_stmt) or 0)
        stmt = (
            select(LectureAnalysis)
            .where(LectureAnalysis.lecture_id == lecture_id)
            .order_by(desc(LectureAnalysis.analysis_version))
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), total

    def next_lecture_version(self, lecture_id: UUID) -> int:
        max_ver = self.db.scalar(
            select(func.max(LectureAnalysis.analysis_version)).where(
                LectureAnalysis.lecture_id == lecture_id
            )
        )
        return int(max_ver or 0) + 1

    def create_lecture_analysis(
        self,
        *,
        lecture_id: UUID,
        user_id: UUID,
        provider: str,
        model: str,
        output_language: str,
        analysis_depth: str,
        config_metadata: dict[str, Any],
    ) -> LectureAnalysis:
        version = self.next_lecture_version(lecture_id)
        analysis = LectureAnalysis(
            lecture_id=lecture_id,
            user_id=user_id,
            provider=provider,
            model=model,
            output_language=output_language,
            analysis_depth=analysis_depth,
            analysis_version=version,
            status="pending",
            config_metadata=config_metadata,
            token_usage={},
        )
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def save_chunk_result(
        self,
        *,
        analysis_id: UUID,
        sequence_number: int,
        start_time: float,
        end_time: float,
        estimated_tokens: int,
        segment_ids: list[str],
        structured_output: dict[str, Any],
    ) -> AnalysisChunk:
        chunk = AnalysisChunk(
            analysis_id=analysis_id,
            sequence_number=sequence_number,
            start_time=start_time,
            end_time=end_time,
            estimated_tokens=estimated_tokens,
            segment_ids=segment_ids,
            processing_status="completed",
            structured_output=structured_output,
        )
        self.db.add(chunk)
        self.db.commit()
        self.db.refresh(chunk)
        return chunk

    def complete_lecture_analysis(
        self,
        analysis: LectureAnalysis,
        *,
        structured_output: dict[str, Any],
        token_usage: dict[str, int],
    ) -> LectureAnalysis:
        analysis.status = "completed"
        analysis.structured_output = structured_output
        analysis.token_usage = token_usage
        analysis.completed_at = datetime.now(UTC)
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def fail_lecture_analysis(
        self,
        analysis: LectureAnalysis,
        *,
        error_code: str,
        error_message: str,
    ) -> LectureAnalysis:
        analysis.status = "failed"
        analysis.error_code = error_code
        analysis.error_message = error_message
        analysis.completed_at = datetime.now(UTC)
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def get_latest_playlist_analysis(
        self,
        source_id: UUID,
        *,
        completed_only: bool = False,
    ) -> PlaylistAnalysis | None:
        stmt = select(PlaylistAnalysis).where(PlaylistAnalysis.source_id == source_id)
        if completed_only:
            stmt = stmt.where(PlaylistAnalysis.status == "completed")
        stmt = stmt.order_by(desc(PlaylistAnalysis.analysis_version)).limit(1)
        return self.db.scalar(stmt)

    def create_playlist_analysis(
        self,
        *,
        source_id: UUID,
        user_id: UUID,
        provider: str,
        model: str,
        output_language: str,
    ) -> PlaylistAnalysis:
        max_ver = self.db.scalar(
            select(func.max(PlaylistAnalysis.analysis_version)).where(
                PlaylistAnalysis.source_id == source_id
            )
        )
        analysis = PlaylistAnalysis(
            source_id=source_id,
            user_id=user_id,
            provider=provider,
            model=model,
            output_language=output_language,
            analysis_version=int(max_ver or 0) + 1,
            status="pending",
            token_usage={},
        )
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def complete_playlist_analysis(
        self,
        analysis: PlaylistAnalysis,
        *,
        structured_output: dict[str, Any],
        token_usage: dict[str, int],
    ) -> PlaylistAnalysis:
        analysis.status = "completed"
        analysis.structured_output = structured_output
        analysis.token_usage = token_usage
        analysis.completed_at = datetime.now(UTC)
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def fail_playlist_analysis(
        self,
        analysis: PlaylistAnalysis,
        *,
        error_code: str,
        error_message: str,
    ) -> PlaylistAnalysis:
        analysis.status = "failed"
        analysis.error_code = error_code
        analysis.error_message = error_message
        analysis.completed_at = datetime.now(UTC)
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis
