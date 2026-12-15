"""Persistence repository for Source, Lecture, Transcript, and TranscriptSegment."""

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models.lecture import Lecture
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.ingestion.contracts import YouTubeVideoMetadata
from app.transcripts.contracts import TranscriptSegmentContract


class SourceRepository:
    """Encapsulates SQLAlchemy persistence for ingestion sources and transcripts."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_source_by_id(self, source_id: UUID) -> Source | None:
        return self.db.get(Source, source_id)

    def get_lecture_by_id(self, lecture_id: UUID) -> Lecture | None:
        return self.db.get(Lecture, lecture_id)

    def find_duplicate_source(
        self,
        *,
        user_id: UUID,
        project_id: UUID | None,
        youtube_video_id: str | None,
        youtube_playlist_id: str | None,
    ) -> Source | None:
        stmt = select(Source).where(Source.user_id == user_id)
        if project_id is not None:
            stmt = stmt.where(Source.project_id == project_id)
        else:
            stmt = stmt.where(Source.project_id.is_(None))

        if youtube_playlist_id is not None:
            stmt = stmt.where(Source.youtube_playlist_id == youtube_playlist_id)
        elif youtube_video_id is not None:
            stmt = stmt.where(
                Source.youtube_video_id == youtube_video_id,
                Source.youtube_playlist_id.is_(None),
            )
        else:
            return None
        return self.db.scalar(stmt)

    def list_sources_for_user(
        self,
        *,
        user_id: UUID,
        project_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Source], int]:
        count_stmt = select(func.count()).select_from(Source).where(Source.user_id == user_id)
        stmt = select(Source).where(Source.user_id == user_id)
        if project_id is not None:
            count_stmt = count_stmt.where(Source.project_id == project_id)
            stmt = stmt.where(Source.project_id == project_id)

        total = int(self.db.scalar(count_stmt) or 0)
        stmt = stmt.order_by(desc(Source.created_at)).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), total

    def create_source_with_lectures(
        self,
        *,
        user_id: UUID,
        project_id: UUID | None,
        source_type: str,
        source_url: str,
        original_url: str,
        youtube_video_id: str | None,
        youtube_playlist_id: str | None,
        title: str,
        description: str | None,
        channel_name: str | None,
        channel_id: str | None,
        thumbnail_url: str | None,
        total_videos: int,
        videos: list[YouTubeVideoMetadata],
        selected_video_ids: set[str] | None,
        file_sha256: str | None = None,
        document_filename: str | None = None,
        page_count: int | None = None,
    ) -> Source:
        source = Source(
            user_id=user_id,
            project_id=project_id,
            source_type=source_type,
            source_url=source_url,
            original_url=original_url,
            youtube_video_id=youtube_video_id,
            youtube_playlist_id=youtube_playlist_id,
            title=title[:300],
            description=description,
            channel_name=channel_name[:200] if channel_name else None,
            channel_id=channel_id,
            thumbnail_url=thumbnail_url,
            total_videos=total_videos,
            file_sha256=file_sha256,
            document_filename=document_filename[:300] if document_filename else None,
            page_count=page_count,
        )
        self.db.add(source)
        self.db.flush()

        seen_videos: set[str] = set()
        for video in videos:
            if video.youtube_video_id in seen_videos:
                continue
            seen_videos.add(video.youtube_video_id)
            is_selected = (
                video.youtube_video_id in selected_video_ids
                if selected_video_ids is not None
                else video.availability_status == "available"
            )
            lecture = Lecture(
                source_id=source.id,
                youtube_video_id=video.youtube_video_id,
                title=video.title[:300],
                description=video.description,
                channel_name=video.channel_name[:200] if video.channel_name else None,
                channel_id=video.channel_id,
                duration_seconds=video.duration_seconds,
                published_at=video.published_at,
                original_url=video.original_url,
                playlist_position=video.playlist_position,
                thumbnail_url=video.thumbnail_url,
                availability_status=video.availability_status,
                processing_status="pending",
                is_selected=is_selected,
            )
            self.db.add(lecture)

        self.db.commit()
        self.db.refresh(source)
        return source

    def update_lecture_selection(
        self,
        source: Source,
        *,
        selected_video_ids: set[str] | None,
        select_all: bool | None,
    ) -> Source:
        for lecture in source.lectures:
            if select_all is True:
                lecture.is_selected = lecture.availability_status == "available"
            elif select_all is False:
                lecture.is_selected = False
            elif selected_video_ids is not None:
                lecture.is_selected = lecture.youtube_video_id in selected_video_ids
            self.db.add(lecture)
        self.db.commit()
        self.db.refresh(source)
        return source

    def upsert_transcript(
        self,
        lecture: Lecture,
        *,
        language: str,
        original_language: str | None,
        source_method: str,
        full_text: str,
        status: str,
        failure_reason: str | None,
        segments: list[TranscriptSegmentContract],
    ) -> Transcript:
        existing = self.db.scalar(select(Transcript).where(Transcript.lecture_id == lecture.id))
        if existing is not None:
            existing.language = language
            existing.original_language = original_language
            existing.source_method = source_method
            existing.full_text = full_text
            existing.status = status
            existing.failure_reason = failure_reason
            existing.segments.clear()
            self.db.flush()
            transcript = existing
        else:
            transcript = Transcript(
                lecture_id=lecture.id,
                language=language,
                original_language=original_language,
                source_method=source_method,
                full_text=full_text,
                status=status,
                failure_reason=failure_reason,
            )
            self.db.add(transcript)
            self.db.flush()

        for seg in segments:
            transcript.segments.append(
                TranscriptSegment(
                    sequence_number=seg.sequence_number,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    text=seg.text,
                )
            )

        lecture.processing_status = "completed" if status == "completed" else "failed"
        self.db.add(lecture)
        self.db.commit()
        self.db.refresh(transcript)
        return transcript

    def delete_source(self, source: Source) -> None:
        self.db.delete(source)
        self.db.commit()
