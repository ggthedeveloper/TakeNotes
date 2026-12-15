"""Bounded multi-turn conversation context, summarization, and follow-up resolution."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from app.db.models.rag import RAGConversation, RAGConversationMessage
from app.providers.contracts import StructuredGenerationRequest
from app.providers.interfaces.base import BaseLLMProvider
from app.rag.chunking import count_rag_tokens
from app.rag.consent import validate_rag_provider_consent

_FOLLOWUP_HINT_RE = re.compile(
    r"\b(it|its|they|them|their|this|that|these|those|above|previous|earlier|"
    r"second point|first point|more simply|simpler|example|why does|continue|"
    r"exam[- ]oriented|elaborate|clarify|compare it|iska|iske|woh|uske)\b",
    re.IGNORECASE,
)
_AMBIGUOUS_ONLY_RE = re.compile(
    r"^(explain|clarify|elaborate|continue|why|how|example|more)\s*(that|this|it)?[?.!]*$",
    re.IGNORECASE,
)
_TOPIC_STOPWORDS = {
    "what",
    "is",
    "are",
    "the",
    "a",
    "an",
    "explain",
    "define",
    "how",
    "why",
    "does",
    "do",
    "in",
    "of",
    "and",
    "or",
    "with",
    "to",
    "for",
    "compare",
    "between",
    "give",
    "me",
    "more",
    "simply",
    "example",
    "about",
    "please",
    "can",
    "you",
    "tell",
    "kya",
    "hai",
    "aur",
    "kaise",
}


class ContextualRewriteLLMOutput(BaseModel):
    """Structured LLM output for optional follow-up query disambiguation."""

    standalone_query: str = Field(..., min_length=1, max_length=500)


class ConversationSummaryLLMOutput(BaseModel):
    """Structured LLM output for optional older-turn conversation summarization."""

    summary: str = Field(..., min_length=1, max_length=1500)


@dataclass(frozen=True)
class ConversationContextConfig:
    """Bounds for multi-turn conversation history and summarization."""

    max_history_tokens: int = 900
    max_recent_messages: int = 6
    summarize_threshold_messages: int = 8


@dataclass(frozen=True)
class FollowupResolutionResult:
    """Resolved standalone retrieval query plus ambiguity/dependency flags."""

    original_query: str
    standalone_query: str
    depends_on_history: bool
    needs_clarification: bool
    clarification_prompt: str | None
    resolved_topic: str | None
    used_llm_rewrite: bool = False


@dataclass(frozen=True)
class ConversationContextBundle:
    """Bounded conversation context passed alongside freshly retrieved lecture evidence."""

    history_block: str
    summary_block: str | None
    history_tokens: int
    included_message_count: int
    previous_citation_refs: list[str] = field(default_factory=list)
    updated_summary_text: str | None = None
    updated_summary_up_to_seq: int | None = None


def _extract_topic_anchor(messages: list[RAGConversationMessage]) -> str | None:
    """Extract the most recent substantive topic keywords from conversation history."""
    for msg in reversed(messages):
        if msg.role != "user":
            continue
        cleaned = " ".join(msg.content.split()).strip()
        if not cleaned or _AMBIGUOUS_ONLY_RE.match(cleaned):
            continue
        words = [
            w
            for w in re.findall(r"[0-9A-Za-z\u0900-\u097F_-]+", cleaned)
            if w.lower() not in _TOPIC_STOPWORDS and len(w) > 1
        ]
        if words:
            return " ".join(words[:8])
    for msg in reversed(messages):
        if msg.role == "assistant" and msg.citations:
            titles = [c.lecture_title for c in msg.citations if c.lecture_title]
            if titles:
                return titles[0]
    return None


async def resolve_followup_query(
    *,
    query: str,
    recent_messages: list[RAGConversationMessage],
    llm_provider: BaseLLMProvider | None = None,
    allow_external_transmission: bool = False,
    ollama_allow_remote: bool = False,
) -> FollowupResolutionResult:
    """Resolve follow-up pronouns/references into a standalone retrieval query safely."""
    cleaned = " ".join(query.split()).strip()
    is_followup = bool(_FOLLOWUP_HINT_RE.search(cleaned)) or bool(
        _AMBIGUOUS_ONLY_RE.match(cleaned)
    ) or (
        bool(recent_messages)
        and bool(re.match(r"^(and|or|what about|how about)\b", cleaned, re.IGNORECASE))
    )

    if not is_followup:
        return FollowupResolutionResult(
            original_query=query,
            standalone_query=cleaned,
            depends_on_history=False,
            needs_clarification=False,
            clarification_prompt=None,
            resolved_topic=None,
        )

    if not recent_messages:
        if _AMBIGUOUS_ONLY_RE.match(cleaned) or bool(_FOLLOWUP_HINT_RE.search(cleaned)):
            return FollowupResolutionResult(
                original_query=query,
                standalone_query=cleaned,
                depends_on_history=True,
                needs_clarification=True,
                clarification_prompt=(
                    "Your question refers to a previous topic, but this conversation has no "
                    "prior messages yet. Please name the concept or lecture you want to ask about."
                ),
                resolved_topic=None,
            )
        return FollowupResolutionResult(
            original_query=query,
            standalone_query=cleaned,
            depends_on_history=False,
            needs_clarification=False,
            clarification_prompt=None,
            resolved_topic=None,
        )

    anchor = _extract_topic_anchor(recent_messages)
    if anchor is None:
        return FollowupResolutionResult(
            original_query=query,
            standalone_query=cleaned,
            depends_on_history=True,
            needs_clarification=True,
            clarification_prompt=(
                "Could you clarify which concept or topic from your lectures you are referring to?"
            ),
            resolved_topic=None,
        )

    standalone = f"{anchor}: {cleaned}" if anchor.lower() not in cleaned.lower() else cleaned
    used_llm = False

    if llm_provider is not None and llm_provider.provider_name != "mock":
        try:
            validate_rag_provider_consent(
                provider_name=llm_provider.provider_name,
                allow_external_transmission=allow_external_transmission,
                ollama_allow_remote=ollama_allow_remote,
            )
            turns_preview = "\n".join(
                f"{m.role}: {m.content[:200]}" for m in recent_messages[-4:]
            )
            req = StructuredGenerationRequest(
                prompt=(
                    f"Recent turns:\n{turns_preview}\n\n"
                    f"Follow-up question: {cleaned}\n"
                    "Rewrite into a self-contained academic search query."
                ),
                system_prompt=(
                    "Resolve pronouns using recent turns without inventing new concepts."
                ),
                output_schema=ContextualRewriteLLMOutput,
                temperature=0.0,
            )
            resp = await llm_provider.generate_structured_with_usage(req)
            out = resp.output
            assert isinstance(out, ContextualRewriteLLMOutput)
            candidate = " ".join(out.standalone_query.split()).strip()
            if candidate:
                standalone = candidate
                used_llm = True
        except Exception:
            used_llm = False

    return FollowupResolutionResult(
        original_query=query,
        standalone_query=standalone,
        depends_on_history=True,
        needs_clarification=False,
        clarification_prompt=None,
        resolved_topic=anchor,
        used_llm_rewrite=used_llm,
    )


def _deterministic_summarize_turns(messages: list[RAGConversationMessage]) -> str:
    """Build a bounded deterministic AI-marked summary of older conversation turns."""
    topics: list[str] = []
    sources: list[str] = []
    for msg in messages:
        if msg.role == "user":
            snippet = " ".join(msg.content.split())[:100]
            if snippet:
                topics.append(snippet)
        elif msg.role == "assistant":
            for cit in msg.citations:
                ref = f"{cit.course_name or 'Course'} / {cit.lecture_title} ({cit.timestamp_label})"
                if ref not in sources:
                    sources.append(ref)
    topic_str = "; ".join(topics[-4:]) if topics else "general study questions"
    source_str = "; ".join(sources[:5]) if sources else "none cited"
    return (
        f"[AI-generated conversation summary — NOT authoritative lecture evidence] "
        f"Earlier questions covered: {topic_str}. "
        f"Previously referenced lecture sources: {source_str}."
    )


async def build_conversation_context(
    *,
    conversation: RAGConversation,
    all_messages: list[RAGConversationMessage],
    config: ConversationContextConfig | None = None,
    llm_provider: BaseLLMProvider | None = None,
    allow_external_transmission: bool = False,
    ollama_allow_remote: bool = False,
) -> ConversationContextBundle:
    """Select bounded recent turns and optionally summarize older turns."""
    cfg = config or ConversationContextConfig()
    if not all_messages:
        return ConversationContextBundle(
            history_block="",
            summary_block=None,
            history_tokens=0,
            included_message_count=0,
        )

    cutoff_idx = max(0, len(all_messages) - cfg.max_recent_messages)
    older = all_messages[:cutoff_idx]
    recent = all_messages[cutoff_idx:]

    updated_summary: str | None = None
    updated_seq: int | None = None
    summary_block: str | None = conversation.summary_text

    if len(all_messages) >= cfg.summarize_threshold_messages and older:
        last_older_seq = older[-1].sequence_number
        if conversation.summary_up_to_seq < last_older_seq:
            if llm_provider is not None and llm_provider.provider_name != "mock":
                try:
                    validate_rag_provider_consent(
                        provider_name=llm_provider.provider_name,
                        allow_external_transmission=allow_external_transmission,
                        ollama_allow_remote=ollama_allow_remote,
                    )
                    transcript_turns = "\n".join(
                        f"{m.role}#{m.sequence_number}: {m.content[:220]}" for m in older[-8:]
                    )
                    req = StructuredGenerationRequest(
                        prompt=f"Summarize older study turns concisely:\n{transcript_turns}",
                        system_prompt=(
                            "Summarize user questions and preferences only. Never invent citations."
                        ),
                        output_schema=ConversationSummaryLLMOutput,
                        temperature=0.0,
                    )
                    resp = await llm_provider.generate_structured_with_usage(req)
                    out = resp.output
                    assert isinstance(out, ConversationSummaryLLMOutput)
                    summary_block = (
                        "[AI-generated conversation summary — NOT authoritative lecture evidence] "
                        + out.summary.strip()
                    )
                except Exception:
                    summary_block = _deterministic_summarize_turns(older)
            else:
                summary_block = _deterministic_summarize_turns(older)
            updated_summary = summary_block
            updated_seq = last_older_seq

    budget = cfg.max_history_tokens
    running_tokens = 0
    if summary_block:
        sum_tokens = count_rag_tokens(summary_block)
        if sum_tokens <= budget // 2:
            running_tokens += sum_tokens
        else:
            summary_block = None

    selected_lines: list[str] = []
    prev_refs: list[str] = []
    included = 0
    for msg in reversed(recent):
        role_label = (
            "Student"
            if msg.role == "user"
            else "Previous Assistant Explanation (NOT authoritative lecture evidence)"
        )
        cit_refs = [
            f"[{c.citation_id}: {c.lecture_title} @ {c.timestamp_label}]"
            for c in msg.citations
        ]
        for ref in cit_refs:
            if ref not in prev_refs:
                prev_refs.append(ref)
        line = f"{role_label}: {msg.content.strip()}"
        if cit_refs:
            line += f" (Prior citations: {', '.join(cit_refs)})"
        line_tokens = count_rag_tokens(line)
        if selected_lines and running_tokens + line_tokens > budget:
            break
        selected_lines.insert(0, line)
        running_tokens += line_tokens
        included += 1

    history_block = "\n".join(selected_lines)
    return ConversationContextBundle(
        history_block=history_block,
        summary_block=summary_block,
        history_tokens=running_tokens,
        included_message_count=included,
        previous_citation_refs=prev_refs,
        updated_summary_text=updated_summary,
        updated_summary_up_to_seq=updated_seq,
    )
