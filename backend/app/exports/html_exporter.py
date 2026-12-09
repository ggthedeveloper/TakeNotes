"""Standalone Sanitized HTML5 + Responsive CSS Export Engine."""

from __future__ import annotations

import html
import re

from app.exports.schemas import ExportConfiguration, filter_notes_document_sections
from app.exports.text_converters import build_diagram_svg
from app.notes.schemas import ContentBlock, LectureNotesDocument

_DANGEROUS_URI_RE = re.compile(r"(javascript|vbscript|data:text/html)\s*:", re.IGNORECASE)


def _clean_text(value: str | None) -> str:
    """Strictly HTML-escape text and strip active script/URI patterns."""
    if not value:
        return ""
    cleaned = _DANGEROUS_URI_RE.sub("[blocked]:", value)
    return html.escape(cleaned, quote=True)


def _fmt_ts(seconds: float) -> str:
    whole = max(0, int(seconds))
    return f"{whole // 60:02d}:{whole % 60:02d}"


def _render_block_html(blk: ContentBlock, include_refs: bool) -> str:
    ref_badge = ""
    if include_refs and blk.source_references:
        r = blk.source_references[0]
        ref_badge = (
            f'<span class="ref-pill" title="Source timestamp">'
            f"{_fmt_ts(r.start_time)}–{_fmt_ts(r.end_time)}</span>"
        )

    if blk.block_type == "heading":
        return (
            f'<div class="blk blk-heading">'
            f"<h4>{_clean_text(blk.title or blk.text)}</h4>{ref_badge}</div>"
        )

    if blk.block_type == "definition":
        title = _clean_text(blk.title or "Definition")
        return (
            '<div class="blk blk-def">'
            f'<div class="blk-hdr"><strong>{title}</strong>{ref_badge}</div>'
            f"<p>{_clean_text(blk.text)}</p>"
            "</div>"
        )

    if blk.block_type == "equation":
        vars_html = ""
        if blk.variables:
            items = "".join(
                f"<li><code>{_clean_text(k)}</code>: {_clean_text(v)}</li>"
                for k, v in blk.variables.items()
            )
            vars_html = f'<ul class="var-list">{items}</ul>'
        title = _clean_text(blk.title or "Equation")
        return (
            '<div class="blk blk-eq">'
            f'<div class="blk-hdr"><strong>{title}</strong>{ref_badge}</div>'
            f'<div class="math-box"><code>{_clean_text(blk.latex or blk.text)}</code></div>'
            f"{vars_html}</div>"
        )

    if blk.block_type == "derivation":
        steps = "".join(f"<li><code>{_clean_text(st)}</code></li>" for st in blk.steps)
        title = _clean_text(blk.title or "Derivation")
        return (
            '<div class="blk blk-deriv">'
            f'<div class="blk-hdr"><strong>{title}</strong>{ref_badge}</div>'
            f"<ol>{steps}</ol></div>"
        )

    if blk.block_type == "solved_problem" and blk.solved_problem is not None:
        sp = blk.solved_problem
        steps = "".join(f"<li>{_clean_text(st)}</li>" for st in sp.steps)
        ans = (
            f'<div class="answer-pill">Answer: {_clean_text(sp.final_answer)}</div>'
            if sp.final_answer
            else ""
        )
        title = _clean_text(blk.title or "Example")
        return (
            '<div class="blk blk-solved">'
            f'<div class="blk-hdr"><strong>Solved Problem: {title}</strong>{ref_badge}</div>'
            f"<p>{_clean_text(sp.problem_statement)}</p>"
            f"<ol>{steps}</ol>{ans}</div>"
        )

    if blk.block_type == "comparison_table":
        hdrs = "".join(f"<th>{_clean_text(h)}</th>" for h in blk.table_headers)
        rows_html = "".join(
            "<tr>" + "".join(f"<td>{_clean_text(c)}</td>" for c in row) + "</tr>"
            for row in blk.table_rows
        )
        title = _clean_text(blk.title or "Comparison")
        return (
            '<div class="blk blk-table">'
            f'<div class="blk-hdr"><strong>{title}</strong>{ref_badge}</div>'
            f"<table><thead><tr>{hdrs}</tr></thead><tbody>{rows_html}</tbody></table></div>"
        )

    if blk.block_type == "diagram_spec" and blk.diagram is not None:
        svg = build_diagram_svg(blk.diagram)
        title = _clean_text(blk.diagram.title)
        return (
            '<div class="blk blk-diagram">'
            f'<div class="blk-hdr"><strong>{title}</strong>{ref_badge}</div>'
            f'<div class="svg-wrap">{svg}</div>'
            f'<p class="caption">{_clean_text(blk.diagram.caption)}</p></div>'
        )

    if blk.block_type in {"professor_observation", "callout"}:
        title = _clean_text(blk.title or "Important Note")
        return (
            '<div class="blk blk-callout">'
            f'<div class="blk-hdr"><strong>{title}</strong>{ref_badge}</div>'
            f"<p>{_clean_text(blk.text)}</p></div>"
        )

    if blk.block_type in {"bullet_list", "numbered_list"}:
        tag = "ol" if blk.block_type == "numbered_list" else "ul"
        li = "".join(f"<li>{_clean_text(it)}</li>" for it in blk.items)
        hdr = f"<h5>{_clean_text(blk.title)}</h5>" if blk.title else ""
        return f'<div class="blk">{hdr}{ref_badge}<{tag}>{li}</{tag}></div>'

    if blk.block_type == "revision_flashcard":
        return (
            '<details class="blk blk-flashcard">'
            f"<summary>Flashcard: {_clean_text(blk.title or blk.text)} {ref_badge}</summary>"
            f"<p>{_clean_text(blk.answer or '')}</p></details>"
        )

    title_html = f"<h5>{_clean_text(blk.title)}</h5>" if blk.title else ""
    return f'<div class="blk">{title_html}{ref_badge}<p>{_clean_text(blk.text)}</p></div>'


def export_standalone_html(
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> str:
    """Render a self-contained, XSS-safe, responsive, printable HTML5 document."""
    filtered = filter_notes_document_sections(doc, config)

    toc_html = ""
    if config.include_toc and filtered.table_of_contents:
        toc_items = "".join(
            f'<li><a href="#{_clean_text(t.section_id)}">'
            f"{t.sequence_number}. {_clean_text(t.title)}</a> "
            f'<span>{_fmt_ts(t.start_time)}</span></li>'
            for t in filtered.table_of_contents
        )
        toc_html = f'<nav class="toc"><h2>Table of Contents</h2><ul>{toc_items}</ul></nav>'

    sections_html: list[str] = []
    for sec in filtered.sections:
        sec_blocks = "".join(
            _render_block_html(blk, config.include_source_references) for blk in sec.blocks
        )
        subs_html = "".join(
            '<div class="subsection">'
            f"<h3>{sec.sequence_number}.{sub.sequence_number} {_clean_text(sub.title)}</h3>"
            + "".join(
                _render_block_html(blk, config.include_source_references) for blk in sub.blocks
            )
            + "</div>"
            for sub in sec.subsections
        )
        lec_badge = (
            f'<span class="lec-badge">{_clean_text(sec.lecture_title)}</span>'
            if sec.lecture_title
            else ""
        )
        sec_title = (
            f"{sec.sequence_number}. {_clean_text(sec.title)}"
            if config.section_numbering
            else _clean_text(sec.title)
        )
        sections_html.append(
            f'<details class="section-card" id="{_clean_text(sec.section_id)}" open>'
            f"<summary>{lec_badge}<span>{sec_title}</span></summary>"
            f'<div class="section-body">'
            f'<p class="sec-summary">{_clean_text(sec.summary)}</p>'
            f"{sec_blocks}{subs_html}</div></details>"
        )

    formula_html = ""
    if config.include_formula_sheet and filtered.formula_sheet:
        rows = "".join(
            f"<tr><td>{_clean_text(f.name)}</td><td><code>{_clean_text(f.latex)}</code></td></tr>"
            for f in filtered.formula_sheet
        )
        formula_html = (
            '<section class="card"><h2>Formula Sheet</h2>'
            f"<table><thead><tr><th>Name</th><th>Expression</th></tr></thead><tbody>{rows}</tbody></table>"
            "</section>"
        )

    glossary_html = ""
    if config.include_glossary and filtered.glossary:
        dl_items = "".join(
            f"<dt>{_clean_text(g.term)}</dt><dd>{_clean_text(g.definition)}</dd>"
            for g in filtered.glossary
        )
        glossary_html = f'<section class="card"><h2>Glossary</h2><dl>{dl_items}</dl></section>'

    watermark_html = (
        f'<div class="watermark">{_clean_text(config.watermark_text)}</div>'
        if config.watermark_text
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="{_clean_text(filtered.language)}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; style-src 'unsafe-inline';
                 img-src data:; script-src 'unsafe-inline';" />
  <title>{_clean_text(filtered.title)}</title>
  <style>
    :root {{
      --bg: #f8fafc; --surface: #ffffff; --text: #0f172a; --muted: #475569;
      --border: #e2e8f0; --accent: #4f46e5; --accent-soft: #eef2ff;
    }}
    [data-theme="dark"] {{
      --bg: #020617; --surface: #0f172a; --text: #f1f5f9; --muted: #94a3b8;
      --border: #1e293b; --accent: #818cf8; --accent-soft: #1e1b4b;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.6;
    }}
    .container {{ max-width: 960px; margin: 0 auto; padding: 24px 16px 64px; }}
    .toolbar {{
      display: flex; flex-wrap: wrap; gap: 10px; justify-content: space-between;
      align-items: center; margin-bottom: 20px; padding: 12px 16px;
      background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    }}
    .toolbar input {{
      flex: 1; min-width: 200px; padding: 8px 12px; border: 1px solid var(--border);
      border-radius: 8px; background: var(--bg); color: var(--text);
    }}
    .btn {{
      padding: 8px 14px; border-radius: 8px; border: 1px solid var(--border);
      background: var(--accent-soft); color: var(--accent); font-weight: 600; cursor: pointer;
    }}
    .hero, .toc, .section-card, .card {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 20px; margin-bottom: 18px;
    }}
    .section-card summary {{
      font-size: 1.15rem; font-weight: 700; cursor: pointer; list-style: none;
      display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
    }}
    .lec-badge, .ref-pill {{
      font-size: 0.72rem; padding: 2px 8px; border-radius: 999px;
      background: var(--accent-soft); color: var(--accent); font-weight: 600;
    }}
    .blk {{ margin: 14px 0; }}
    .blk-def {{
      border-left: 4px solid var(--accent); padding: 10px 14px;
      background: var(--accent-soft); border-radius: 8px;
    }}
    .blk-eq, .blk-deriv {{
      padding: 12px; border: 1px solid var(--border);
      border-radius: 10px; background: var(--bg);
    }}
    .blk-callout {{
      border-left: 4px solid #d97706; padding: 10px 14px;
      background: rgba(245, 158, 11, 0.1); border-radius: 8px;
    }}
    .blk-solved {{
      border-left: 4px solid #10b981; padding: 10px 14px;
      background: rgba(16, 185, 129, 0.08); border-radius: 8px;
    }}
    .math-box {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.95rem; overflow-x: auto;
    }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
    th, td {{
      border: 1px solid var(--border); padding: 8px 10px;
      text-align: left; font-size: 0.9rem;
    }}
    .svg-wrap svg {{ max-width: 100%; height: auto; }}
    .watermark {{
      position: fixed; bottom: 12px; right: 16px; opacity: 0.35;
      font-size: 0.75rem; pointer-events: none;
    }}
    .hidden {{ display: none !important; }}
    @media print {{
      .toolbar {{ display: none; }}
      body {{ background: #ffffff; color: #000000; }}
      .section-card, .hero, .toc, .card {{ break-inside: avoid-page; border-color: #cbd5e1; }}
    }}
  </style>
</head>
<body>
  {watermark_html}
  <div class="container">
    <div class="toolbar">
      <input id="note-search" type="search"
             placeholder="Search exported notes..." aria-label="Search notes" />
      <button id="theme-btn" class="btn" type="button">Toggle Light / Dark</button>
      <button id="print-btn" class="btn" type="button">Print</button>
    </div>
    <header class="hero">
      <h1>{_clean_text(filtered.title)}</h1>
      <p style="color: var(--muted)">{_clean_text(filtered.subtitle)}</p>
      <p>{_clean_text(filtered.overview)}</p>
    </header>
    {toc_html}
    {"".join(sections_html)}
    {formula_html}
    {glossary_html}
  </div>
  <script>
    (function () {{
      var root = document.documentElement;
      document.getElementById("theme-btn").addEventListener("click", function () {{
        var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", next);
      }});
      document.getElementById("print-btn").addEventListener("click", function () {{
        window.print();
      }});
      document.getElementById("note-search").addEventListener("input", function (ev) {{
        var q = (ev.target.value || "").trim().toLowerCase();
        var cards = document.querySelectorAll(".section-card");
        for (var i = 0; i < cards.length; i++) {{
          var text = (cards[i].textContent || "").toLowerCase();
          cards[i].classList.toggle("hidden", Boolean(q) && text.indexOf(q) === -1);
        }}
      }});
    }})();
  </script>
</body>
</html>
"""
