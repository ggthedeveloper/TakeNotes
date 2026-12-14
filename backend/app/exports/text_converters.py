"""Deterministic TXT, Markdown, and Vector SVG Converters from LectureNotesDocument."""

from __future__ import annotations

import html
import io
import re
import xml.etree.ElementTree as ET
import zipfile

from app.exports.schemas import ExportConfiguration, filter_notes_document_sections
from app.handwriting.diagram_renderer import _parse_mermaid_graph
from app.notes.schemas import ContentBlock, DiagramSpec, LectureNotesDocument


def _fmt_ts(seconds: float) -> str:
    whole = max(0, int(seconds))
    return f"{whole // 60:02d}:{whole % 60:02d}"


def _format_refs(block: ContentBlock, include_refs: bool) -> str:
    if not include_refs or not block.source_references:
        return ""
    r = block.source_references[0]
    return f" [{_fmt_ts(r.start_time)}-{_fmt_ts(r.end_time)}]"


def _strip_label_prefix(title: str | None, label: str, fallback: str) -> str:
    raw = (title or "").strip()
    if not raw:
        return fallback
    cleaned = re.sub(rf"^{re.escape(label)}\s*[:\-—]\s*", "", raw, flags=re.IGNORECASE).strip()
    if cleaned.lower() == label.lower():
        return fallback
    return cleaned or fallback


def build_diagram_svg(diagram: DiagramSpec) -> str:
    """Build a valid scalable vector <svg> illustration from a DiagramSpec."""
    nodes, edges = _parse_mermaid_graph(diagram.mermaid_code)
    if not nodes:
        nodes = [(f"N{i + 1}", lbl) for i, lbl in enumerate(diagram.concept_labels[:6])] or [
            ("N1", diagram.title)
        ]

    cols = 2 if len(nodes) >= 4 else 1
    rows = (len(nodes) + cols - 1) // cols
    box_w = 240
    box_h = 54
    gap_x = 52
    gap_y = 40
    pad_x = 24
    pad_y = 48

    base_w = pad_x * 2 + cols * box_w + max(0, cols - 1) * gap_x
    svg_w = max(base_w, min(680, len(diagram.title) * 9 + pad_x * 2))
    svg_h = pad_y + rows * box_h + max(0, rows - 1) * gap_y + 28

    positions: dict[str, tuple[int, int]] = {}
    for idx, (nid, _label) in enumerate(nodes):
        r = idx // cols
        c = idx % cols
        x = pad_x + c * (box_w + gap_x)
        y = pad_y + r * (box_h + gap_y)
        positions[nid] = (x, y)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" '
        f'aria-label="{html.escape(diagram.title, quote=True)}">',
        "<defs>"
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">'
        '<path d="M0,0 L0,6 L9,3 z" fill="#4f46e5"/>'
        "</marker></defs>",
        f'<rect x="0" y="0" width="{svg_w}" height="{svg_h}" '
        'rx="10" fill="#f8fafc" stroke="#cbd5e1"/>',
        f'<text x="{pad_x}" y="26" font-family="system-ui, sans-serif" font-size="14" '
        f'font-weight="700" fill="#1e293b">{html.escape(diagram.title)}</text>',
    ]

    for src, dst, dashed in edges:
        if src not in positions or dst not in positions:
            continue
        sx, sy = positions[src]
        dx, dy = positions[dst]
        x1, y1 = sx + box_w // 2, sy + box_h
        x2, y2 = dx + box_w // 2, dy
        if y1 >= y2:
            y1 = sy + box_h // 2
            y2 = dy + box_h // 2
            x1 = sx + box_w if dx > sx else sx
            x2 = dx if dx > sx else dx + box_w
        dash_attr = ' stroke-dasharray="5,4"' if dashed else ""
        parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="#4f46e5" stroke-width="2"{dash_attr} marker-end="url(#arrow)"/>'
        )

    for nid, label in nodes:
        x, y = positions[nid]
        short_lbl = label[:34] + ("..." if len(label) > 34 else "")
        parts.append(
            f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="8" '
            f'fill="#ffffff" stroke="#6366f1" stroke-width="1.6"/>'
        )
        parts.append(
            f'<text x="{x + box_w // 2}" y="{y + box_h // 2 + 5}" text-anchor="middle" '
            'font-family="system-ui, sans-serif" font-size="12.5" '
            'font-weight="600" fill="#0f172a">'
            f"{html.escape(short_lbl)}</text>"
        )

    parts.append("</svg>")
    svg_text = "\n".join(parts)
    ET.fromstring(svg_text)  # Validate well-formed XML SVG
    return svg_text


def export_svg_package(
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> tuple[bytes, str, str, int]:
    """Generate standalone vector SVG or ZIP package of all SVG diagrams/illustrations."""
    filtered = filter_notes_document_sections(doc, config)
    svgs: list[tuple[str, str]] = []
    idx = 0
    for sec in filtered.sections:
        for blk in [*sec.blocks, *(b for s in sec.subsections for b in s.blocks)]:
            if blk.block_type == "diagram_spec" and blk.diagram is not None:
                idx += 1
                svgs.append((f"diagram_{idx:02d}.svg", build_diagram_svg(blk.diagram)))

    if not svgs:
        # Build a clean vector overview flowchart so SVG export always yields valid SVG
        overview_spec = DiagramSpec(
            diagram_id="doc-overview",
            title=filtered.title,
            diagram_type="flowchart",
            mermaid_code="\n".join(
                ["flowchart TD"]
                + [
                    f'    S{i}["{sec.title[:30]}"]'
                    for i, sec in enumerate(filtered.sections[:6], start=1)
                ]
                + [
                    f"    S{i} --> S{i + 1}"
                    for i in range(1, min(6, len(filtered.sections)))
                ]
            ),
            concept_labels=[sec.title for sec in filtered.sections[:6]] or [filtered.title],
        )
        svgs.append(("document_overview.svg", build_diagram_svg(overview_spec)))

    if len(svgs) == 1:
        raw = svgs[0][1].encode("utf-8")
        return raw, svgs[0][0], "image/svg+xml", 1

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, content in svgs:
            zf.writestr(fname, content.encode("utf-8"))
    return buf.getvalue(), "diagrams_svg_bundle.zip", "application/zip", len(svgs)


def convert_notes_to_txt(
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> str:
    """Deterministically convert LectureNotesDocument into structured plain text."""
    filtered = filter_notes_document_sections(doc, config)
    lines: list[str] = [
        filtered.title.upper(),
        "=" * min(72, max(12, len(filtered.title))),
    ]
    if filtered.subtitle:
        lines.append(filtered.subtitle)
    lines.append(
        f"Mode: {filtered.generation_mode} | Language: {filtered.language} | "
        f"Scope: {filtered.scope}"
    )
    lines.append("")

    if filtered.overview:
        lines.extend(["OVERVIEW", "--------", filtered.overview, ""])

    if filtered.learning_objectives:
        lines.append("LEARNING OBJECTIVES")
        lines.append("-------------------")
        for obj in filtered.learning_objectives:
            lines.append(f" * {obj}")
        lines.append("")

    if config.include_toc and filtered.table_of_contents:
        lines.append("TABLE OF CONTENTS")
        lines.append("-----------------")
        for item in filtered.table_of_contents:
            lec = f" ({item.lecture_title})" if item.lecture_title else ""
            lines.append(
                f" {item.sequence_number}. {item.title}{lec} [{_fmt_ts(item.start_time)}]"
            )
        lines.append("")

    def _emit_block(blk: ContentBlock, indent: str = "") -> None:
        ref = _format_refs(blk, config.include_source_references)
        if blk.block_type == "heading":
            heading = blk.title or blk.text
            lines.extend([f"{indent}{heading}{ref}", f"{indent}{'-' * len(heading)}"])
        elif blk.block_type == "definition":
            def_title = _strip_label_prefix(blk.title, "Definition", "Term")
            lines.append(f"{indent}[DEFINITION] {def_title}{ref}: {blk.text}")
        elif blk.block_type == "equation":
            lines.append(f"{indent}[EQUATION] {blk.title or 'Formula'}{ref}:")
            lines.append(f"{indent}  {blk.latex or blk.text}")
            for var, desc in blk.variables.items():
                lines.append(f"{indent}    - {var}: {desc}")
        elif blk.block_type == "derivation":
            deriv_title = _strip_label_prefix(blk.title, "Derivation", "Derivation")
            lines.append(f"{indent}[DERIVATION] {deriv_title}{ref}:")
            for idx, step in enumerate(blk.steps, start=1):
                lines.append(f"{indent}  {idx}) {step}")
        elif blk.block_type == "solved_problem" and blk.solved_problem is not None:
            sp = blk.solved_problem
            prob_title = _strip_label_prefix(blk.title, "Solved Problem", "Example")
            lines.append(f"{indent}[SOLVED PROBLEM] {prob_title}{ref}:")
            lines.append(f"{indent}  Problem: {sp.problem_statement}")
            for idx, step in enumerate(sp.steps, start=1):
                lines.append(f"{indent}  Step {idx}: {step}")
            if sp.final_answer:
                lines.append(f"{indent}  Final Answer: {sp.final_answer}")
        elif blk.block_type == "comparison_table":
            lines.append(f"{indent}[TABLE] {blk.title or 'Comparison'}{ref}:")
            if blk.table_headers:
                lines.append(f"{indent}  | {' | '.join(blk.table_headers)} |")
            for row in blk.table_rows:
                lines.append(f"{indent}  | {' | '.join(row)} |")
        elif blk.block_type == "diagram_spec" and blk.diagram is not None:
            lines.append(f"{indent}[DIAGRAM] {blk.diagram.title}{ref}:")
            nodes, edges = _parse_mermaid_graph(blk.diagram.mermaid_code)
            node_map = dict(nodes)
            if edges:
                for s, d, _ in edges:
                    lines.append(f"{indent}  {node_map.get(s, s)} --> {node_map.get(d, d)}")
            else:
                for _nid, lbl in nodes:
                    lines.append(f"{indent}  [{lbl}]")
        elif blk.block_type in {"professor_observation", "callout"}:
            lines.append(f"{indent}[NOTE: {blk.title or 'Observation'}]{ref} {blk.text}")
        elif blk.block_type in {"bullet_list", "numbered_list"}:
            if blk.title:
                lines.append(f"{indent}{blk.title}{ref}:")
            for idx, it in enumerate(blk.items, start=1):
                marker = f"{idx}." if blk.block_type == "numbered_list" else "*"
                lines.append(f"{indent}  {marker} {it}")
        elif blk.block_type == "revision_flashcard":
            lines.append(f"{indent}[FLASHCARD Q]{ref} {blk.title or blk.text}")
            if blk.answer:
                lines.append(f"{indent}  Answer: {blk.answer}")
        else:
            if blk.title:
                lines.append(f"{indent}{blk.title}{ref}: {blk.text}")
            elif blk.text:
                lines.append(f"{indent}{blk.text}{ref}")
        lines.append("")

    last_lecture: str | None = None
    for sec in filtered.sections:
        if sec.lecture_title and sec.lecture_title != last_lecture:
            lines.extend([f"*** {sec.lecture_title} ***", ""])
            last_lecture = sec.lecture_title
        sec_hdr = (
            f"{sec.sequence_number}. {sec.title}" if config.section_numbering else sec.title
        )
        lines.extend([sec_hdr, "-" * min(72, max(8, len(sec_hdr)))])
        if sec.summary:
            lines.extend([sec.summary, ""])
        for blk in sec.blocks:
            _emit_block(blk)
        for sub in sec.subsections:
            sub_hdr = f"  {sec.sequence_number}.{sub.sequence_number} {sub.title}"
            lines.append(sub_hdr)
            for blk in sub.blocks:
                _emit_block(blk, indent="  ")

    if config.include_formula_sheet and filtered.formula_sheet:
        lines.extend(["FORMULA SHEET", "-------------"])
        for f in filtered.formula_sheet:
            lines.append(f" * {f.name}: {f.latex}")
        lines.append("")

    if config.include_glossary and filtered.glossary:
        lines.extend(["GLOSSARY", "--------"])
        for g in filtered.glossary:
            lines.append(f" * {g.term}: {g.definition}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def convert_notes_to_markdown(
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> str:
    """Deterministically convert LectureNotesDocument into structured Markdown."""
    filtered = filter_notes_document_sections(doc, config)
    lines: list[str] = [f"# {filtered.title}"]
    if filtered.subtitle:
        lines.append(f"_{filtered.subtitle}_")
    lines.append("")

    if filtered.overview:
        lines.extend(["## Overview", "", filtered.overview, ""])

    if filtered.learning_objectives:
        lines.extend(["## Learning Objectives", ""])
        for obj in filtered.learning_objectives:
            lines.append(f"- {obj}")
        lines.append("")

    if config.include_toc and filtered.table_of_contents:
        lines.extend(["## Table of Contents", ""])
        for item in filtered.table_of_contents:
            anchor = re.sub(r"[^a-z0-9]+", "-", item.title.lower()).strip("-")
            lec = f" ({item.lecture_title})" if item.lecture_title else ""
            lines.append(
                f"{item.sequence_number}. [{item.title}{lec}](#{anchor}) "
                f"— `{_fmt_ts(item.start_time)}`"
            )
        lines.append("")

    def _emit_md_block(blk: ContentBlock) -> None:
        ref = _format_refs(blk, config.include_source_references)
        if blk.block_type == "heading":
            lines.extend([f"#### {blk.title or blk.text}{ref}", ""])
        elif blk.block_type == "definition":
            def_title = _strip_label_prefix(blk.title, "Definition", "Term")
            lines.extend([f"> **Definition — {def_title}**{ref}: {blk.text}", ""])
        elif blk.block_type == "equation":
            if blk.title:
                lines.append(f"**{blk.title}**{ref}")
            lines.extend(["", "$$", blk.latex or blk.text, "$$", ""])
            if blk.variables:
                for var, desc in blk.variables.items():
                    lines.append(f"- `{var}`: {desc}")
                lines.append("")
        elif blk.block_type == "derivation":
            deriv_title = _strip_label_prefix(blk.title, "Derivation", "Steps")
            lines.append(f"**Derivation: {deriv_title}**{ref}")
            lines.append("")
            for idx, st in enumerate(blk.steps, start=1):
                lines.append(f"{idx}. `{st}`")
            lines.append("")
        elif blk.block_type == "solved_problem" and blk.solved_problem is not None:
            sp = blk.solved_problem
            prob_title = _strip_label_prefix(blk.title, "Solved Problem", "Worked Example")
            lines.extend(
                [
                    f"#### Solved Problem: {prob_title}{ref}",
                    "",
                    sp.problem_statement,
                    "",
                ]
            )
            for idx, st in enumerate(sp.steps, start=1):
                lines.append(f"{idx}. {st}")
            if sp.final_answer:
                lines.extend(["", f"**Final Answer:** `{sp.final_answer}`"])
            lines.append("")
        elif blk.block_type == "comparison_table" and blk.table_headers:
            if blk.title:
                lines.extend([f"**{blk.title}**{ref}", ""])
            lines.append("| " + " | ".join(blk.table_headers) + " |")
            lines.append("| " + " | ".join("---" for _ in blk.table_headers) + " |")
            for row in blk.table_rows:
                padded = list(row[: len(blk.table_headers)]) + [""] * max(
                    0, len(blk.table_headers) - len(row)
                )
                lines.append("| " + " | ".join(padded) + " |")
            lines.append("")
        elif blk.block_type == "diagram_spec" and blk.diagram is not None:
            lines.extend(
                [
                    f"**Diagram: {blk.diagram.title}**{ref}",
                    "",
                    "```mermaid",
                    blk.diagram.mermaid_code,
                    "```",
                    "",
                ]
            )
        elif blk.block_type in {"professor_observation", "callout"}:
            lines.extend([f"> **Note ({blk.title or 'Observation'})**{ref}: {blk.text}", ""])
        elif blk.block_type in {"bullet_list", "numbered_list"}:
            if blk.title:
                lines.extend([f"**{blk.title}**{ref}", ""])
            for idx, it in enumerate(blk.items, start=1):
                prefix = f"{idx}." if blk.block_type == "numbered_list" else "-"
                lines.append(f"{prefix} {it}")
            lines.append("")
        elif blk.block_type == "revision_flashcard":
            lines.extend([f"- **Q ({blk.title or blk.text})**{ref}: {blk.answer or ''}", ""])
        else:
            if blk.title:
                lines.append(f"**{blk.title}**{ref}")
                lines.append("")
            if blk.text:
                lines.extend([blk.text, ""])

    last_lecture: str | None = None
    for sec in filtered.sections:
        if sec.lecture_title and sec.lecture_title != last_lecture:
            lines.extend(["---", "", f"## {sec.lecture_title}", ""])
            last_lecture = sec.lecture_title
        heading = f"{sec.sequence_number}. {sec.title}" if config.section_numbering else sec.title
        lines.extend([f"## {heading}", ""])
        if sec.summary:
            lines.extend([f"_{sec.summary}_", ""])
        for blk in sec.blocks:
            _emit_md_block(blk)
        for sub in sec.subsections:
            lines.extend([f"### {sec.sequence_number}.{sub.sequence_number} {sub.title}", ""])
            for blk in sub.blocks:
                _emit_md_block(blk)

    if config.include_formula_sheet and filtered.formula_sheet:
        lines.extend(["## Formula Sheet", "", "| Formula | Expression |", "| --- | --- |"])
        for f in filtered.formula_sheet:
            lines.append(f"| {f.name} | `{f.latex}` |")
        lines.append("")

    if config.include_glossary and filtered.glossary:
        lines.extend(["## Glossary", ""])
        for g in filtered.glossary:
            lines.append(f"- **{g.term}**: {g.definition}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
