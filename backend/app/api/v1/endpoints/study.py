"""Authenticated Phase RAG-7 academic study tools endpoints."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_secret_store
from app.core.config import Settings, get_settings
from app.db.models.study import (
    StudyFlashcard,
    StudyMaterial,
    StudyQuizQuestion,
    StudySession,
)
from app.db.models.study import (
    StudySessionResponse as StudySessionResponseModel,
)
from app.db.models.user import User
from app.db.session import get_db
from app.providers.secret_store import SecretStore
from app.schemas.study import (
    FlashcardsGenerateRequest,
    QuizGenerateRequest,
    StudyExportFormat,
    StudyFlashcardResponse,
    StudyFlashcardUpdateRequest,
    StudyMaterialListResponse,
    StudyMaterialRenameRequest,
    StudyMaterialResponse,
    StudyMaterialSummaryResponse,
    StudyQuizQuestionResponse,
    StudySessionAnswerResponse,
    StudySessionCreateRequest,
    StudySessionListResponse,
    StudySessionResponse,
    StudySessionSubmissionResponse,
    StudySessionSubmitRequest,
    SummaryGenerateRequest,
)
from app.services.study_service import StudyService

router = APIRouter(prefix="/study", tags=["Study Tools"])


def _json_loads(raw: str, default: Any) -> Any:
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return default


def _parse_uuids(raw: str) -> list[UUID]:
    vals = _json_loads(raw, [])
    if not isinstance(vals, list):
        return []
    out: list[UUID] = []
    for item in vals:
        try:
            out.append(UUID(str(item)))
        except ValueError:
            continue
    return out


def _to_flashcard_response(card: StudyFlashcard) -> StudyFlashcardResponse:
    cits = _json_loads(card.citations_json, [])
    return StudyFlashcardResponse(
        id=card.id,
        material_id=card.material_id,
        card_type=card.card_type,
        prompt=card.prompt,
        answer=card.answer,
        explanation=card.explanation,
        topic=card.topic,
        difficulty=card.difficulty,
        course_name=card.course_name,
        lecture_title=card.lecture_title,
        citations=cits if isinstance(cits, list) else [],
        mastery_status=card.mastery_status,
        is_bookmarked=card.is_bookmarked,
        sequence_number=card.sequence_number,
        created_at=card.created_at,
        updated_at=card.updated_at,
    )


def _to_question_response(question: StudyQuizQuestion) -> StudyQuizQuestionResponse:
    options = _json_loads(question.options_json, [])
    expected = _json_loads(question.expected_concepts_json, [])
    cits = _json_loads(question.citations_json, [])
    return StudyQuizQuestionResponse(
        id=question.id,
        material_id=question.material_id,
        question_type=question.question_type,
        question_text=question.question_text,
        options=options if isinstance(options, list) else [],
        correct_answer=_json_loads(question.correct_answer_json, ""),
        expected_concepts=expected if isinstance(expected, list) else [],
        explanation=question.explanation,
        difficulty=question.difficulty,
        topic=question.topic,
        citations=cits if isinstance(cits, list) else [],
        sequence_number=question.sequence_number,
        created_at=question.created_at,
        updated_at=question.updated_at,
    )


def _to_material_summary(material: StudyMaterial) -> StudyMaterialSummaryResponse:
    return StudyMaterialSummaryResponse(
        id=material.id,
        title=material.title,
        material_type=material.material_type,
        summary_style=material.summary_style,
        detail_level=material.detail_level,
        language=material.language,
        topic=material.topic,
        course_ids=_parse_uuids(material.course_ids_json),
        lecture_ids=_parse_uuids(material.lecture_ids_json),
        insufficient_evidence=material.insufficient_evidence,
        missing_information=material.missing_information,
        provider=material.provider,
        model=material.model,
        is_external_provider=material.is_external_provider,
        flashcard_count=len(material.flashcards),
        question_count=len(material.quiz_questions),
        created_at=material.created_at,
        updated_at=material.updated_at,
    )


def _to_material_response(material: StudyMaterial) -> StudyMaterialResponse:
    content = _json_loads(material.content_json, {})
    cits = _json_loads(material.citations_json, [])
    return StudyMaterialResponse(
        id=material.id,
        title=material.title,
        material_type=material.material_type,
        summary_style=material.summary_style,
        detail_level=material.detail_level,
        language=material.language,
        topic=material.topic,
        course_ids=_parse_uuids(material.course_ids_json),
        lecture_ids=_parse_uuids(material.lecture_ids_json),
        insufficient_evidence=material.insufficient_evidence,
        missing_information=material.missing_information,
        provider=material.provider,
        model=material.model,
        is_external_provider=material.is_external_provider,
        flashcard_count=len(material.flashcards),
        question_count=len(material.quiz_questions),
        content=content if isinstance(content, dict) else {},
        citations=cits if isinstance(cits, list) else [],
        flashcards=[_to_flashcard_response(c) for c in material.flashcards],
        quiz_questions=[_to_question_response(q) for q in material.quiz_questions],
        created_at=material.created_at,
        updated_at=material.updated_at,
    )


def _to_answer_response(resp: StudySessionResponseModel) -> StudySessionAnswerResponse:
    missing = _json_loads(resp.missing_concepts_json, [])
    cits = _json_loads(resp.citations_json, [])
    return StudySessionAnswerResponse(
        id=resp.id,
        session_id=resp.session_id,
        question_id=resp.question_id,
        flashcard_id=resp.flashcard_id,
        submitted_answer=_json_loads(resp.submitted_answer_json, None),
        is_correct=resp.is_correct,
        is_skipped=resp.is_skipped,
        score=resp.score,
        feedback_text=resp.feedback_text,
        missing_concepts=missing if isinstance(missing, list) else [],
        citations=cits if isinstance(cits, list) else [],
        grading_method=resp.grading_method,
        created_at=resp.created_at,
    )


def _to_session_response(session: StudySession) -> StudySessionResponse:
    return StudySessionResponse(
        id=session.id,
        material_id=session.material_id,
        session_type=session.session_type,
        status=session.status,
        started_at=session.started_at,
        ended_at=session.ended_at,
        attempted_count=session.attempted_count,
        correct_count=session.correct_count,
        incorrect_count=session.incorrect_count,
        skipped_count=session.skipped_count,
        score_percent=session.score_percent,
        responses=[_to_answer_response(r) for r in session.responses],
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> StudyService:
    return StudyService(db, settings=settings, secret_store=secret_store)


@router.post(
    "/summaries/generate",
    response_model=StudyMaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_summary(
    payload: SummaryGenerateRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyMaterialResponse:
    material = await service.generate_summary(
        user_id=current_user.id,
        title=payload.title,
        style=payload.style,
        detail_level=payload.detail_level,
        language=payload.language,
        topic=payload.topic,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
        provider=payload.provider,
        model=payload.model,
        allow_external_transmission=payload.allow_external_transmission,
    )
    return _to_material_response(material)


@router.post(
    "/flashcards/generate",
    response_model=StudyMaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_flashcards(
    payload: FlashcardsGenerateRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyMaterialResponse:
    material = await service.generate_flashcards(
        user_id=current_user.id,
        title=payload.title,
        card_type=payload.card_type,
        count=payload.count,
        difficulty=payload.difficulty,
        language=payload.language,
        topic=payload.topic,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
        provider=payload.provider,
        model=payload.model,
        allow_external_transmission=payload.allow_external_transmission,
    )
    return _to_material_response(material)


@router.post(
    "/quizzes/generate",
    response_model=StudyMaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_quiz(
    payload: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyMaterialResponse:
    material = await service.generate_quiz(
        user_id=current_user.id,
        title=payload.title,
        question_types=list(payload.question_types),
        count=payload.count,
        difficulty=payload.difficulty,
        language=payload.language,
        topic=payload.topic,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
        provider=payload.provider,
        model=payload.model,
        allow_external_transmission=payload.allow_external_transmission,
    )
    return _to_material_response(material)


@router.get("/materials", response_model=StudyMaterialListResponse)
def list_materials(
    material_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyMaterialListResponse:
    items, total = service.list_materials(
        user_id=current_user.id,
        material_type=material_type,
        limit=limit,
        offset=offset,
    )
    return StudyMaterialListResponse(
        items=[_to_material_summary(item) for item in items],
        total=total,
    )


@router.get("/materials/{material_id}", response_model=StudyMaterialResponse)
def get_material(
    material_id: UUID,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyMaterialResponse:
    material = service.get_material(user_id=current_user.id, material_id=material_id)
    return _to_material_response(material)


@router.patch("/materials/{material_id}", response_model=StudyMaterialResponse)
def rename_material(
    material_id: UUID,
    payload: StudyMaterialRenameRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyMaterialResponse:
    material = service.rename_material(
        user_id=current_user.id,
        material_id=material_id,
        title=payload.title,
    )
    return _to_material_response(material)


@router.delete(
    "/materials/{material_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_material(
    material_id: UUID,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> Response:
    service.delete_material(user_id=current_user.id, material_id=material_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/flashcards/{flashcard_id}", response_model=StudyFlashcardResponse)
def update_flashcard(
    flashcard_id: UUID,
    payload: StudyFlashcardUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudyFlashcardResponse:
    card = service.update_flashcard(
        user_id=current_user.id,
        flashcard_id=flashcard_id,
        prompt=payload.prompt,
        answer=payload.answer,
        mastery_status=payload.mastery_status,
        is_bookmarked=payload.is_bookmarked,
    )
    return _to_flashcard_response(card)


@router.delete(
    "/flashcards/{flashcard_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_flashcard(
    flashcard_id: UUID,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> Response:
    service.delete_flashcard(user_id=current_user.id, flashcard_id=flashcard_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sessions",
    response_model=StudySessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_session(
    payload: StudySessionCreateRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudySessionResponse:
    session = service.start_session(
        user_id=current_user.id,
        material_id=payload.material_id,
        session_type=payload.session_type,
    )
    return _to_session_response(session)


@router.get("/sessions", response_model=StudySessionListResponse)
def list_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudySessionListResponse:
    items, total = service.list_sessions(user_id=current_user.id, limit=limit, offset=offset)
    return StudySessionListResponse(
        items=[_to_session_response(item) for item in items],
        total=total,
    )


@router.get("/sessions/{session_id}", response_model=StudySessionResponse)
def get_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudySessionResponse:
    session = service.get_session(user_id=current_user.id, session_id=session_id)
    return _to_session_response(session)


@router.post(
    "/sessions/{session_id}/responses",
    response_model=StudySessionSubmissionResponse,
)
async def submit_session_response(
    session_id: UUID,
    payload: StudySessionSubmitRequest,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudySessionSubmissionResponse:
    session, response = await service.submit_quiz_response(
        user_id=current_user.id,
        session_id=session_id,
        question_id=payload.question_id,
        submitted_answer=payload.submitted_answer,
        skip=payload.skip,
        provider=payload.provider,
        allow_external_transmission=payload.allow_external_transmission,
    )
    return StudySessionSubmissionResponse(
        session=_to_session_response(session),
        response=_to_answer_response(response),
    )


@router.post("/sessions/{session_id}/finish", response_model=StudySessionResponse)
def finish_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> StudySessionResponse:
    session = service.finish_session(user_id=current_user.id, session_id=session_id)
    return _to_session_response(session)


@router.get("/materials/{material_id}/export")
def export_material(
    material_id: UUID,
    format: StudyExportFormat = Query(default="markdown"),
    current_user: User = Depends(get_current_user),
    service: StudyService = Depends(_service),
) -> Response:
    content, media_type, filename = service.export_material(
        user_id=current_user.id,
        material_id=material_id,
        export_format=format,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
