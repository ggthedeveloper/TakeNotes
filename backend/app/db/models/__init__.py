"""SQLAlchemy ORM models package."""

from app.db.models.ai_provider_configuration import AIProviderConfiguration
from app.db.models.analysis import AnalysisChunk, LectureAnalysis, PlaylistAnalysis
from app.db.models.export import DocumentExport
from app.db.models.handwriting import (
    HandwritingGlyph,
    HandwritingJob,
    HandwritingProfile,
    HandwritingProfileVersion,
    HandwrittenRender,
)
from app.db.models.lecture import Lecture
from app.db.models.notes import NotesDocument, NotesDocumentVersion, NotesGenerationJob
from app.db.models.processing_job import ProcessingJob
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.models.transcript import Transcript, TranscriptSegment
from app.db.models.user import User

__all__ = [
    "User",
    "Project",
    "AIProviderConfiguration",
    "Source",
    "Lecture",
    "Transcript",
    "TranscriptSegment",
    "ProcessingJob",
    "LectureAnalysis",
    "AnalysisChunk",
    "PlaylistAnalysis",
    "NotesDocument",
    "NotesDocumentVersion",
    "NotesGenerationJob",
    "HandwritingProfile",
    "HandwritingGlyph",
    "HandwritingProfileVersion",
    "HandwrittenRender",
    "HandwritingJob",
    "DocumentExport",
]
