"""Grounded Mermaid diagram specification builder and validator."""

from __future__ import annotations

import re

from app.notes.schemas import DiagramSpec
from app.understanding.schemas import LectureUnderstanding, Topic

_ALLOWED_MERMAID_HEADERS = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "stateDiagram",
    "mindmap",
)


def _sanitize_label(label: str, max_len: int = 44) -> str:
    cleaned = re.sub(r'["`\[\]\(\){}|<>]', "", label).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if len(cleaned) > max_len:
        cleaned = f"{cleaned[: max_len - 3].rstrip()}..."
    return cleaned or "Concept"


def _normalize_term(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]+", " ", value.lower())).strip()


def validate_diagram_spec(diagram: DiagramSpec, allowed_terms: set[str]) -> DiagramSpec:
    """Validate Mermaid syntax basics and verify node labels match grounded terms."""
    lines = [line.strip() for line in diagram.mermaid_code.splitlines() if line.strip()]
    if not lines or not any(lines[0].startswith(hdr) for hdr in _ALLOWED_MERMAID_HEADERS):
        return diagram.model_copy(
            update={
                "is_grounded": False,
                "caption": f"{diagram.caption} [Invalid Mermaid header]".strip(),
            }
        )

    if len(lines) < 2:
        return diagram.model_copy(
            update={
                "is_grounded": False,
                "caption": f"{diagram.caption} [Diagram missing nodes or edges]".strip(),
            }
        )

    normalized_allowed = {_normalize_term(t) for t in allowed_terms if t.strip()}
    if diagram.concept_labels and normalized_allowed:
        for label in diagram.concept_labels:
            norm_label = _normalize_term(label)
            if not norm_label:
                continue
            if not any(
                norm_label in allowed or allowed in norm_label for allowed in normalized_allowed
            ):
                return diagram.model_copy(
                    update={
                        "is_grounded": False,
                        "caption": (
                            f"{diagram.caption} [Ungrounded concept label: {label}]".strip()
                        ),
                    }
                )

    return diagram.model_copy(update={"is_grounded": True})


def build_topic_diagram(
    *,
    topic: Topic,
    understanding: LectureUnderstanding,
) -> DiagramSpec | None:
    """Create a grounded Mermaid concept/subtopic flow diagram from Phase 3 data."""
    concept_by_id = {c.concept_id: c for c in understanding.concepts}
    topic_concepts = [
        concept_by_id[cid] for cid in topic.concept_ids if cid in concept_by_id
    ]
    if not topic_concepts:
        topic_concepts = [
            c
            for c in understanding.concepts
            if any(
                topic.start_time <= ref.start_time <= topic.end_time
                for ref in c.source_references
            )
        ]

    # Prefer concept relationship diagram when >= 2 concepts exist; else topic subtopic map.
    if len(topic_concepts) >= 2:
        lines = ["flowchart TD"]
        node_ids: dict[str, str] = {}
        labels: list[str] = []
        for idx, concept in enumerate(topic_concepts[:6], start=1):
            nid = f"C{idx}"
            node_ids[concept.concept_id] = nid
            node_ids[concept.title.lower()] = nid
            label = _sanitize_label(concept.title)
            labels.append(concept.title)
            lines.append(f'    {nid}["{label}"]')

        edge_added = False
        for concept in topic_concepts[:6]:
            target_id = node_ids[concept.concept_id]
            for prereq in concept.prerequisites:
                src_id = node_ids.get(prereq) or node_ids.get(prereq.lower())
                if src_id and src_id != target_id:
                    lines.append(f"    {src_id} --> {target_id}")
                    edge_added = True
            for related in concept.related_concepts:
                rel_id = node_ids.get(related) or node_ids.get(related.lower())
                if rel_id and rel_id != target_id:
                    lines.append(f"    {target_id} -.-> {rel_id}")
                    edge_added = True

        if not edge_added:
            ordered_ids = [node_ids[c.concept_id] for c in topic_concepts[:6]]
            for idx in range(len(ordered_ids) - 1):
                lines.append(f"    {ordered_ids[idx]} --> {ordered_ids[idx + 1]}")

        spec = DiagramSpec(
            diagram_id=f"diag-{topic.topic_id}",
            title=f"Concept Flow: {topic.title}",
            diagram_type="flowchart",
            mermaid_code="\n".join(lines),
            caption="Concept progression grounded directly in the lecture teaching sequence.",
            concept_labels=labels,
            is_grounded=True,
            source_references=topic.source_references[:3],
        )
        allowed = {c.title for c in understanding.concepts} | {topic.title}
        return validate_diagram_spec(spec, allowed)

    if len(topic.subtopics) >= 2:
        lines = ["flowchart TD", f'    ROOT["{_sanitize_label(topic.title)}"]']
        labels = [topic.title]
        for idx, subtopic in enumerate(topic.subtopics[:5], start=1):
            sid = f"S{idx}"
            labels.append(subtopic)
            lines.append(f'    {sid}["{_sanitize_label(subtopic)}"]')
            lines.append(f"    ROOT --> {sid}")
        spec = DiagramSpec(
            diagram_id=f"diag-{topic.topic_id}",
            title=f"Topic Breakdown: {topic.title}",
            diagram_type="flowchart",
            mermaid_code="\n".join(lines),
            caption="Subtopics introduced in this section.",
            concept_labels=labels,
            is_grounded=True,
            source_references=topic.source_references[:3],
        )
        allowed = {topic.title, *topic.subtopics}
        return validate_diagram_spec(spec, allowed)

    return None
