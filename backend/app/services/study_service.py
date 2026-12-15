"""Business service for Phase RAG-7 study materials, sessions, grading, and exports."""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, BadRequestError, NotFoundError
from app.db.models.study import (
    StudyFlashcard,
    StudyMaterial,
    StudyQuizQuestion,
    StudySession,
    StudySessionResponse,
)
from app.exports.html_exporter import export_standalone_html
from app.exports.pdf_renderer import render_professional_pdf
from app.exports.schemas import ExportConfiguration
from app.exports.text_converters import convert_notes_to_markdown, convert_notes_to_txt
from app.notes.schemas import ContentBlock, LectureNotesDocument, NotesSection
from app.providers.exceptions import ProviderError
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import MacOSKeychainSecretStore, SecretStore
from app.rag.consent import validate_rag_provider_consent
from app.rag.study_generator import (
    DetailLevel,
    DifficultyLevel,
    FlashcardType,
    QuizQuestionType,
    StudyEvidenceSelector,
    StudyMaterialGenerator,
    SummaryStyle,
)
from app.services.provider_manager_service import ProviderManagerService


def _safe_json_loads(raw: str, default: Any) -> Any:
    try:
        return json.loads(raw)
    except Exception:
        return default


class StudyService:
    """Orchestrates generation, persistence, study sessions, grading, and exports."""

    def __init__(
        self,
        db: Session,
        *,
        settings: Settings | None = None,
        secret_store: SecretStore | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.secret_store: SecretStore = secret_store or MacOSKeychainSecretStore()
        self.selector = StudyEvidenceSelector()
        self.generator = StudyMaterialGenerator()

    def _resolve_llm_and_consent(
        self,
        *,
        user_id: uuid.UUID,
        requested_provider: str | None,
        requested_model: str | None,
        allow_external_transmission: bool,
    ):
        if requested_provider:
            ollama_remote_pre = (
                requested_provider == "ollama"
                and not any(
                    host in self.settings.OLLAMA_BASE_URL.lower()
                    for host in ("localhost", "127.0.0.1", "::1")
                )
            )
            validate_rag_provider_consent(
                provider_name=requested_provider,
                allow_external_transmission=allow_external_transmission,
                ollama_allow_remote=ollama_remote_pre,
            )
        try:
            provider_name, resolved_model, llm_registry = ProviderManagerService(
                self.db, settings=self.settings, secret_store=self.secret_store
            ).resolve_runtime_for_user(
                user_id=user_id,
                requested_provider=requested_provider,
                requested_model=requested_model,
            )
        except ProviderError as exc:
            raise AppException(
                "Requested AI provider is unavailable or not configured.",
                status_code=503,
                code="llm_provider_unavailable",
            ) from exc

        ollama_remote = False
        if provider_name == "ollama":
            ollama_url = llm_registry._settings.OLLAMA_BASE_URL.lower()
            ollama_remote = not any(
                host in ollama_url for host in ("localhost", "127.0.0.1", "::1")
            )

        validate_rag_provider_consent(
            provider_name=provider_name,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )

        try:
            llm_provider = llm_registry.get_llm(provider_name, resolved_model)
        except ProviderError as exc:
            raise AppException(
                "Requested AI provider is unavailable.",
                status_code=503,
                code="llm_provider_unavailable",
            ) from exc
        return llm_provider, ollama_remote

    def _resolve_embedding_provider(self):
        try:
            return ProviderRegistry(self.settings).get_embedding(
                self.settings.RAG_EMBEDDING_PROVIDER
            )
        except ProviderError as exc:
            raise AppException(
                "Configured embedding provider is unavailable.",
                status_code=503,
                code="embedding_provider_unavailable",
            ) from exc

    def _get_owned_material(
        self,
        *,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
    ) -> StudyMaterial:
        mat = self.db.scalar(
            select(StudyMaterial)
            .options(
                selectinload(StudyMaterial.flashcards),
                selectinload(StudyMaterial.quiz_questions),
            )
            .where(StudyMaterial.id == material_id, StudyMaterial.user_id == user_id)
        )
        if mat is None:
            raise NotFoundError("Study material not found.")
        return mat

    async def generate_summary(
        self,
        *,
        user_id: uuid.UUID,
        title: str | None,
        style: SummaryStyle,
        detail_level: DetailLevel,
        language: str,
        topic: str | None,
        course_ids: list[uuid.UUID],
        lecture_ids: list[uuid.UUID],
        provider: str | None = None,
        model: str | None = None,
        allow_external_transmission: bool = False,
    ) -> StudyMaterial:
        llm_provider, ollama_remote = self._resolve_llm_and_consent(
            user_id=user_id,
            requested_provider=provider,
            requested_model=model,
            allow_external_transmission=allow_external_transmission,
        )
        emb = self._resolve_embedding_provider() if topic else None
        bundle = await self.selector.select(
            self.db,
            user_id=user_id,
            course_ids=course_ids,
            lecture_ids=lecture_ids,
            topic=topic,
            embedding_provider=emb,
            max_chunks=8,
            max_context_tokens=self.settings.RAG_MAX_CONTEXT_TOKENS,
        )
        res = await self.generator.generate_summary(
            bundle=bundle,
            style=style,
            detail_level=detail_level,
            language=language,
            topic=topic,
            llm_provider=llm_provider,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )
        mat = StudyMaterial(
            id=uuid.uuid4(),
            user_id=user_id,
            title=(title or res["title"] or "Study Summary")[:200],
            material_type="summary",
            summary_style=style,
            detail_level=detail_level,
            language=language,
            topic=topic,
            course_ids_json=json.dumps([str(x) for x in course_ids]),
            lecture_ids_json=json.dumps([str(x) for x in lecture_ids]),
            content_json=json.dumps(
                {
                    "sections": res["sections"],
                    "explanatory_notes": res["explanatory_notes"],
                    "missing_topics": res["missing_topics"],
                }
            ),
            citations_json=json.dumps(res["citations"]),
            insufficient_evidence=res["insufficient_evidence"],
            missing_information=res["missing_information"],
            provider=res["provider"],
            model=res["model"],
            is_external_provider=res["is_external_provider"],
        )
        self.db.add(mat)
        self.db.commit()
        return self._get_owned_material(user_id=user_id, material_id=mat.id)

    async def generate_flashcards(
        self,
        *,
        user_id: uuid.UUID,
        title: str | None,
        card_type: FlashcardType,
        count: int,
        difficulty: DifficultyLevel,
        language: str,
        topic: str | None,
        course_ids: list[uuid.UUID],
        lecture_ids: list[uuid.UUID],
        provider: str | None = None,
        model: str | None = None,
        allow_external_transmission: bool = False,
    ) -> StudyMaterial:
        llm_provider, ollama_remote = self._resolve_llm_and_consent(
            user_id=user_id,
            requested_provider=provider,
            requested_model=model,
            allow_external_transmission=allow_external_transmission,
        )
        emb = self._resolve_embedding_provider() if topic else None
        bundle = await self.selector.select(
            self.db,
            user_id=user_id,
            course_ids=course_ids,
            lecture_ids=lecture_ids,
            topic=topic,
            embedding_provider=emb,
            max_chunks=min(max(count, 4), 12),
            max_context_tokens=self.settings.RAG_MAX_CONTEXT_TOKENS,
        )
        res = await self.generator.generate_flashcards(
            bundle=bundle,
            card_type=card_type,
            count=count,
            difficulty=difficulty,
            language=language,
            topic=topic,
            llm_provider=llm_provider,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )
        mat = StudyMaterial(
            id=uuid.uuid4(),
            user_id=user_id,
            title=(title or f"{topic or 'Lecture'} Flashcards")[:200],
            material_type="flashcards",
            detail_level="standard",
            language=language,
            topic=topic,
            course_ids_json=json.dumps([str(x) for x in course_ids]),
            lecture_ids_json=json.dumps([str(x) for x in lecture_ids]),
            content_json=json.dumps({"card_type": card_type, "requested_count": count}),
            citations_json=json.dumps(res["citations"]),
            insufficient_evidence=res["insufficient_evidence"],
            missing_information=res["missing_information"],
            provider=res["provider"],
            model=res["model"],
            is_external_provider=res["is_external_provider"],
        )
        self.db.add(mat)
        self.db.flush()

        for seq, card in enumerate(res["cards"], start=1):
            self.db.add(
                StudyFlashcard(
                    id=uuid.uuid4(),
                    material_id=mat.id,
                    user_id=user_id,
                    card_type=card["card_type"],
                    prompt=card["prompt"],
                    answer=card["answer"],
                    explanation=card["explanation"],
                    topic=card["topic"],
                    difficulty=card["difficulty"],
                    course_name=card["course_name"],
                    lecture_title=card["lecture_title"],
                    citations_json=json.dumps(card["citations"]),
                    sequence_number=seq,
                )
            )
        self.db.commit()
        return self._get_owned_material(user_id=user_id, material_id=mat.id)

    async def generate_quiz(
        self,
        *,
        user_id: uuid.UUID,
        title: str | None,
        question_types: list[QuizQuestionType],
        count: int,
        difficulty: DifficultyLevel,
        language: str,
        topic: str | None,
        course_ids: list[uuid.UUID],
        lecture_ids: list[uuid.UUID],
        provider: str | None = None,
        model: str | None = None,
        allow_external_transmission: bool = False,
    ) -> StudyMaterial:
        llm_provider, ollama_remote = self._resolve_llm_and_consent(
            user_id=user_id,
            requested_provider=provider,
            requested_model=model,
            allow_external_transmission=allow_external_transmission,
        )
        emb = self._resolve_embedding_provider() if topic else None
        bundle = await self.selector.select(
            self.db,
            user_id=user_id,
            course_ids=course_ids,
            lecture_ids=lecture_ids,
            topic=topic,
            embedding_provider=emb,
            max_chunks=min(max(count, 4), 12),
            max_context_tokens=self.settings.RAG_MAX_CONTEXT_TOKENS,
        )
        res = await self.generator.generate_quiz(
            bundle=bundle,
            question_types=question_types,
            count=count,
            difficulty=difficulty,
            language=language,
            topic=topic,
            llm_provider=llm_provider,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )
        mat = StudyMaterial(
            id=uuid.uuid4(),
            user_id=user_id,
            title=(title or f"{topic or 'Practice'} Quiz")[:200],
            material_type="quiz",
            detail_level="standard",
            language=language,
            topic=topic,
            course_ids_json=json.dumps([str(x) for x in course_ids]),
            lecture_ids_json=json.dumps([str(x) for x in lecture_ids]),
            content_json=json.dumps({"difficulty": difficulty, "requested_count": count}),
            citations_json=json.dumps(res["citations"]),
            insufficient_evidence=res["insufficient_evidence"],
            missing_information=res["missing_information"],
            provider=res["provider"],
            model=res["model"],
            is_external_provider=res["is_external_provider"],
        )
        self.db.add(mat)
        self.db.flush()

        for seq, q in enumerate(res["questions"], start=1):
            self.db.add(
                StudyQuizQuestion(
                    id=uuid.uuid4(),
                    material_id=mat.id,
                    user_id=user_id,
                    question_type=q["question_type"],
                    question_text=q["question_text"],
                    options_json=json.dumps(q["options"]),
                    correct_answer_json=json.dumps(q["correct_answer"]),
                    expected_concepts_json=json.dumps(q["expected_concepts"]),
                    explanation=q["explanation"],
                    difficulty=q["difficulty"],
                    topic=q["topic"],
                    citations_json=json.dumps(q["citations"]),
                    sequence_number=seq,
                )
            )
        self.db.commit()
        return self._get_owned_material(user_id=user_id, material_id=mat.id)

    def list_materials(
        self,
        *,
        user_id: uuid.UUID,
        material_type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[StudyMaterial], int]:
        stmt = select(StudyMaterial).where(StudyMaterial.user_id == user_id)
        if material_type:
            stmt = stmt.where(StudyMaterial.material_type == material_type)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(StudyMaterial.updated_at.desc()).limit(limit).offset(offset)
            )
        )
        return items, total

    def get_material(self, *, user_id: uuid.UUID, material_id: uuid.UUID) -> StudyMaterial:
        return self._get_owned_material(user_id=user_id, material_id=material_id)

    def rename_material(
        self, *, user_id: uuid.UUID, material_id: uuid.UUID, title: str
    ) -> StudyMaterial:
        mat = self._get_owned_material(user_id=user_id, material_id=material_id)
        cleaned = " ".join(title.split()).strip()
        if not cleaned:
            raise BadRequestError("Title cannot be empty.")
        mat.title = cleaned[:200]
        mat.updated_at = datetime.now(UTC)
        self.db.commit()
        return self._get_owned_material(user_id=user_id, material_id=mat.id)

    def delete_material(self, *, user_id: uuid.UUID, material_id: uuid.UUID) -> None:
        mat = self._get_owned_material(user_id=user_id, material_id=material_id)
        self.db.delete(mat)
        self.db.commit()

    def update_flashcard(
        self,
        *,
        user_id: uuid.UUID,
        flashcard_id: uuid.UUID,
        prompt: str | None = None,
        answer: str | None = None,
        mastery_status: str | None = None,
        is_bookmarked: bool | None = None,
    ) -> StudyFlashcard:
        card = self.db.scalar(
            select(StudyFlashcard).where(
                StudyFlashcard.id == flashcard_id,
                StudyFlashcard.user_id == user_id,
            )
        )
        if card is None:
            raise NotFoundError("Flashcard not found.")
        if prompt is not None and prompt.strip():
            card.prompt = prompt.strip()
        if answer is not None and answer.strip():
            card.answer = answer.strip()
        if mastery_status is not None:
            if mastery_status not in {"new", "known", "difficult"}:
                raise BadRequestError("Invalid mastery_status.")
            card.mastery_status = mastery_status
        if is_bookmarked is not None:
            card.is_bookmarked = is_bookmarked
        self.db.commit()
        self.db.refresh(card)
        return card

    def delete_flashcard(self, *, user_id: uuid.UUID, flashcard_id: uuid.UUID) -> None:
        card = self.db.scalar(
            select(StudyFlashcard).where(
                StudyFlashcard.id == flashcard_id,
                StudyFlashcard.user_id == user_id,
            )
        )
        if card is None:
            raise NotFoundError("Flashcard not found.")
        self.db.delete(card)
        self.db.commit()

    def start_session(
        self,
        *,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
        session_type: str,
    ) -> StudySession:
        mat = self._get_owned_material(user_id=user_id, material_id=material_id)
        sess = StudySession(
            id=uuid.uuid4(),
            user_id=user_id,
            material_id=mat.id,
            session_type=session_type,
            status="in_progress",
        )
        self.db.add(sess)
        self.db.commit()
        return self.get_session(user_id=user_id, session_id=sess.id)

    def get_session(self, *, user_id: uuid.UUID, session_id: uuid.UUID) -> StudySession:
        sess = self.db.scalar(
            select(StudySession)
            .options(selectinload(StudySession.responses))
            .where(StudySession.id == session_id, StudySession.user_id == user_id)
        )
        if sess is None:
            raise NotFoundError("Study session not found.")
        return sess

    def list_sessions(
        self, *, user_id: uuid.UUID, limit: int = 20, offset: int = 0
    ) -> tuple[list[StudySession], int]:
        stmt = select(StudySession).where(StudySession.user_id == user_id)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(StudySession.updated_at.desc()).limit(limit).offset(offset)
            )
        )
        return items, total

    async def submit_quiz_response(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        question_id: uuid.UUID,
        submitted_answer: Any,
        skip: bool = False,
        provider: str | None = None,
        allow_external_transmission: bool = False,
    ) -> tuple[StudySession, StudySessionResponse]:
        sess = self.get_session(user_id=user_id, session_id=session_id)
        if sess.status == "completed":
            raise BadRequestError("Study session is already completed.")

        q = self.db.scalar(
            select(StudyQuizQuestion).where(
                StudyQuizQuestion.id == question_id,
                StudyQuizQuestion.material_id == sess.material_id,
                StudyQuizQuestion.user_id == user_id,
            )
        )
        if q is None:
            raise NotFoundError("Quiz question not found in this session.")

        cits = _safe_json_loads(q.citations_json, [])
        if skip:
            resp_row = StudySessionResponse(
                id=uuid.uuid4(),
                session_id=sess.id,
                question_id=q.id,
                user_id=user_id,
                submitted_answer_json="null",
                is_correct=None,
                is_skipped=True,
                score=0.0,
                feedback_text="Question skipped.",
                missing_concepts_json="[]",
                citations_json=json.dumps(cits),
                grading_method="deterministic",
            )
            sess.skipped_count += 1
        else:
            llm_provider = None
            ollama_remote = False
            if q.question_type == "short_answer" and provider:
                llm_provider, ollama_remote = self._resolve_llm_and_consent(
                    user_id=user_id,
                    requested_provider=provider,
                    requested_model=None,
                    allow_external_transmission=allow_external_transmission,
                )

            graded = await self.generator.evaluate_answer(
                question_type=q.question_type,
                question_text=q.question_text,
                correct_answer=_safe_json_loads(q.correct_answer_json, ""),
                expected_concepts=_safe_json_loads(q.expected_concepts_json, []),
                explanation=q.explanation,
                citations=cits,
                submitted_answer=submitted_answer,
                llm_provider=llm_provider,
                allow_external_transmission=allow_external_transmission,
                ollama_allow_remote=ollama_remote,
            )
            resp_row = StudySessionResponse(
                id=uuid.uuid4(),
                session_id=sess.id,
                question_id=q.id,
                user_id=user_id,
                submitted_answer_json=json.dumps(submitted_answer),
                is_correct=graded.is_correct,
                is_skipped=False,
                score=graded.score,
                feedback_text=graded.feedback_text,
                missing_concepts_json=json.dumps(graded.missing_concepts),
                citations_json=json.dumps(graded.citations),
                grading_method=graded.grading_method,
            )
            sess.attempted_count += 1
            if graded.is_correct:
                sess.correct_count += 1
            else:
                sess.incorrect_count += 1

        self.db.add(resp_row)
        total_graded = sess.correct_count + sess.incorrect_count
        sess.score_percent = (
            round((sess.correct_count / total_graded) * 100.0, 2) if total_graded > 0 else 0.0
        )
        sess.updated_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(resp_row)
        return self.get_session(user_id=user_id, session_id=sess.id), resp_row

    def finish_session(self, *, user_id: uuid.UUID, session_id: uuid.UUID) -> StudySession:
        sess = self.get_session(user_id=user_id, session_id=session_id)
        sess.status = "completed"
        sess.ended_at = datetime.now(UTC)
        self.db.commit()
        return self.get_session(user_id=user_id, session_id=sess.id)

    def _to_notes_document(self, mat: StudyMaterial) -> LectureNotesDocument:
        sections: list[NotesSection] = []
        content = _safe_json_loads(mat.content_json, {})
        lang = mat.language if mat.language in {"en", "hi", "hinglish"} else "en"

        if mat.material_type == "summary":
            for idx, sec in enumerate(content.get("sections", []), start=1):
                blocks = [
                    ContentBlock(
                        block_id=f"b-{idx}",
                        block_type="bullet_list",
                        content="\n".join(sec.get("points", [])),
                        items=list(sec.get("points", [])),
                    )
                ]
                sections.append(
                    NotesSection(
                        section_id=f"sec-{idx}",
                        title=str(sec.get("heading", f"Section {idx}")),
                        sequence_number=idx,
                        blocks=blocks,
                    )
                )
        elif mat.material_type == "flashcards":
            for idx, card in enumerate(mat.flashcards, start=1):
                sections.append(
                    NotesSection(
                        section_id=f"fc-{idx}",
                        title=f"Card {idx}: {card.prompt}",
                        sequence_number=idx,
                        blocks=[
                            ContentBlock(
                                block_id=f"fc-b-{idx}",
                                block_type="paragraph",
                                content=f"Answer: {card.answer}\n{card.explanation}",
                            )
                        ],
                    )
                )
        else:
            for idx, q in enumerate(mat.quiz_questions, start=1):
                opts = _safe_json_loads(q.options_json, [])
                opt_lines = [f"{o['id']}. {o['text']}" for o in opts]
                ans = _safe_json_loads(q.correct_answer_json, "")
                body = "\n".join([*opt_lines, f"Answer: {ans}", q.explanation])
                q_text = q.question_text.strip()
                section_title = (
                    q_text
                    if re.match(rf"^Q{idx}\s*:\s*", q_text, flags=re.IGNORECASE)
                    else f"Q{idx}: {q_text}"
                )
                sections.append(
                    NotesSection(
                        section_id=f"q-{idx}",
                        title=section_title,
                        sequence_number=idx,
                        blocks=[
                            ContentBlock(
                                block_id=f"q-b-{idx}",
                                block_type="paragraph",
                                content=body,
                            )
                        ],
                    )
                )

        if not sections:
            sections.append(
                NotesSection(
                    section_id="sec-1",
                    title="Insufficient Evidence",
                    sequence_number=1,
                    blocks=[
                        ContentBlock(
                            block_id="b-1",
                            block_type="paragraph",
                            content=mat.missing_information or "No verified content.",
                        )
                    ],
                )
            )

        return LectureNotesDocument(
            document_id=str(mat.id),
            title=mat.title,
            subtitle=f"TakeNotes Study {mat.material_type.title()}",
            language=lang,  # type: ignore[arg-type]
            overview=str(content.get("explanatory_notes", "")),
            sections=sections,
            provider=mat.provider,
            model=mat.model,
        )

    def export_material(
        self,
        *,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
        export_format: str,
    ) -> tuple[bytes, str, str]:
        """Export a StudyMaterial using existing TakeNotes PDF/HTML/Markdown/TXT engines."""
        mat = self._get_owned_material(user_id=user_id, material_id=material_id)
        fmt = export_format.lower().strip()

        if fmt == "json":
            payload = {
                "id": str(mat.id),
                "title": mat.title,
                "material_type": mat.material_type,
                "language": mat.language,
                "content": _safe_json_loads(mat.content_json, {}),
                "citations": _safe_json_loads(mat.citations_json, []),
                "flashcards": [
                    {
                        "id": str(c.id),
                        "card_type": c.card_type,
                        "prompt": c.prompt,
                        "answer": c.answer,
                        "explanation": c.explanation,
                        "difficulty": c.difficulty,
                    }
                    for c in mat.flashcards
                ],
                "questions": [
                    {
                        "id": str(q.id),
                        "question_type": q.question_type,
                        "question_text": q.question_text,
                        "options": _safe_json_loads(q.options_json, []),
                        "correct_answer": _safe_json_loads(q.correct_answer_json, ""),
                        "explanation": q.explanation,
                    }
                    for q in mat.quiz_questions
                ],
            }
            return (
                json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
                "application/json",
                f"study_{mat.id.hex[:8]}.json",
            )

        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["Type", "Prompt", "Answer", "Explanation", "Difficulty", "Lecture"])
            for c in mat.flashcards:
                writer.writerow(
                    [
                        c.card_type,
                        c.prompt,
                        c.answer,
                        c.explanation,
                        c.difficulty,
                        c.lecture_title or "",
                    ]
                )
            return (
                buf.getvalue().encode("utf-8"),
                "text/csv; charset=utf-8",
                f"flashcards_{mat.id.hex[:8]}.csv",
            )

        doc = self._to_notes_document(mat)
        cfg = ExportConfiguration(document_id=str(mat.id))
        if fmt == "markdown":
            md = convert_notes_to_markdown(doc, cfg)
            return md.encode("utf-8"), "text/markdown; charset=utf-8", f"study_{mat.id.hex[:8]}.md"
        if fmt == "txt":
            txt = convert_notes_to_txt(doc, cfg)
            return txt.encode("utf-8"), "text/plain; charset=utf-8", f"study_{mat.id.hex[:8]}.txt"
        if fmt == "html":
            html_str = export_standalone_html(doc, cfg)
            return (
                html_str.encode("utf-8"),
                "text/html; charset=utf-8",
                f"study_{mat.id.hex[:8]}.html",
            )
        if fmt == "pdf":
            pdf_bytes, _ = render_professional_pdf(doc=doc, config=cfg)
            return pdf_bytes, "application/pdf", f"study_{mat.id.hex[:8]}.pdf"

        raise BadRequestError(f"Unsupported study export format '{export_format}'.")
