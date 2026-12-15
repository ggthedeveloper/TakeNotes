"""Pydantic v2 request and response schemas for Phase RAG-7 study tools."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

SummaryStyle = Literal[
    "quick_revision",
    "detailed",
    "exam_oriented",
    "topic_wise",
    "definitions",
    "formulas",
    "key_concepts",
    "comparison",
    "chapter_wise",
]
DetailLevel = Literal["concise", "standard", "deep"]
FlashcardType = Literal[
    "definition",
    "concept",
    "qa",
    "comparison",
    "formula",
    "true_false",
    "fill_blank",
]
QuizQuestionType = Literal["mcq", "multi_select", "true_false", "fill_blank", "short_answer"]
DifficultyLevel = Literal["easy", "medium", "hard", "mixed"]
MasteryStatus = Literal["new", "known", "difficult"]
StudySessionType = Literal["flashcard", "quiz"]
StudyExportFormat = Literal["pdf", "html", "markdown", "txt", "csv", "json"]


class StudyCitationSchema(BaseModel):
    citation_id: str = ""
    source_id: str | None = None
    course_id: str | None = None
    course_name: str | None = None
    lecture_id: str | None = None
    lecture_title: str | None = None
    timestamp_label: str | None = None
    excerpt: str = ""


class SummaryGenerateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    style: SummaryStyle = "quick_revision"
    detail_level: DetailLevel = "standard"
    language: str = Field(default="en", max_length=32)
    topic: str | None = Field(default=None, max_length=200)
    course_ids: list[UUID] = Field(default_factory=list)
    lecture_ids: list[UUID] = Field(default_factory=list)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    allow_external_transmission: bool = False


class FlashcardsGenerateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    card_type: FlashcardType = "qa"
    count: int = Field(default=6, ge=1, le=20)
    difficulty: DifficultyLevel = "mixed"
    language: str = Field(default="en", max_length=32)
    topic: str | None = Field(default=None, max_length=200)
    course_ids: list[UUID] = Field(default_factory=list)
    lecture_ids: list[UUID] = Field(default_factory=list)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    allow_external_transmission: bool = False


class QuizGenerateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    question_types: list[QuizQuestionType] = Field(
        default_factory=lambda: ["mcq", "true_false", "fill_blank", "short_answer"],
        min_length=1,
    )
    count: int = Field(default=6, ge=1, le=20)
    difficulty: DifficultyLevel = "mixed"
    language: str = Field(default="en", max_length=32)
    topic: str | None = Field(default=None, max_length=200)
    course_ids: list[UUID] = Field(default_factory=list)
    lecture_ids: list[UUID] = Field(default_factory=list)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    allow_external_transmission: bool = False


class StudyMaterialRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class StudyFlashcardUpdateRequest(BaseModel):
    prompt: str | None = Field(default=None, min_length=1, max_length=2000)
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    mastery_status: MasteryStatus | None = None
    is_bookmarked: bool | None = None


class StudyFlashcardResponse(BaseModel):
    id: UUID
    material_id: UUID
    card_type: str
    prompt: str
    answer: str
    explanation: str
    topic: str | None = None
    difficulty: str
    course_name: str | None = None
    lecture_title: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    mastery_status: str
    is_bookmarked: bool
    sequence_number: int
    created_at: datetime
    updated_at: datetime


class StudyQuizQuestionResponse(BaseModel):
    id: UUID
    material_id: UUID
    question_type: str
    question_text: str
    options: list[Any] = Field(default_factory=list)
    correct_answer: Any
    expected_concepts: list[str] = Field(default_factory=list)
    explanation: str
    difficulty: str
    topic: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    sequence_number: int
    created_at: datetime
    updated_at: datetime


class StudyMaterialSummaryResponse(BaseModel):
    id: UUID
    title: str
    material_type: str
    summary_style: str | None = None
    detail_level: str
    language: str
    topic: str | None = None
    course_ids: list[UUID] = Field(default_factory=list)
    lecture_ids: list[UUID] = Field(default_factory=list)
    insufficient_evidence: bool
    missing_information: str | None = None
    provider: str
    model: str
    is_external_provider: bool
    flashcard_count: int = 0
    question_count: int = 0
    created_at: datetime
    updated_at: datetime


class StudyMaterialResponse(StudyMaterialSummaryResponse):
    content: dict[str, Any] = Field(default_factory=dict)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    flashcards: list[StudyFlashcardResponse] = Field(default_factory=list)
    quiz_questions: list[StudyQuizQuestionResponse] = Field(default_factory=list)


class StudyMaterialListResponse(BaseModel):
    items: list[StudyMaterialSummaryResponse]
    total: int


class StudySessionCreateRequest(BaseModel):
    material_id: UUID
    session_type: StudySessionType = "quiz"


class StudySessionSubmitRequest(BaseModel):
    question_id: UUID
    submitted_answer: Any = None
    skip: bool = False
    provider: str | None = Field(default=None, max_length=64)
    allow_external_transmission: bool = False


class StudySessionAnswerResponse(BaseModel):
    id: UUID
    session_id: UUID
    question_id: UUID | None = None
    flashcard_id: UUID | None = None
    submitted_answer: Any = None
    is_correct: bool | None = None
    is_skipped: bool
    score: float
    feedback_text: str
    missing_concepts: list[str] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    grading_method: str
    created_at: datetime


class StudySessionResponse(BaseModel):
    id: UUID
    material_id: UUID
    session_type: str
    status: str
    started_at: datetime
    ended_at: datetime | None = None
    attempted_count: int
    correct_count: int
    incorrect_count: int
    skipped_count: int
    score_percent: float
    responses: list[StudySessionAnswerResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class StudySessionListResponse(BaseModel):
    items: list[StudySessionResponse]
    total: int


class StudySessionSubmissionResponse(BaseModel):
    session: StudySessionResponse
    response: StudySessionAnswerResponse
