"""Hand-drawn / Clean Mermaid Diagram and Table Rasterizer."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from app.handwriting.registry import _shape_and_rasterize_line
from app.notes.schemas import DiagramSpec


def _parse_mermaid_graph(
    mermaid_code: str,
) -> tuple[list[tuple[str, str]], list[tuple[str, str, bool]]]:
    """Extract ordered (node_id, label) pairs and (src, dst, dashed) edges from Mermaid code."""
    nodes: dict[str, str] = {}
    edges: list[tuple[str, str, bool]] = []

    node_re = re.compile(
        r'([A-Za-z0-9_]+)\s*(?:\["?([^"\]]+)"?\]|\("?([^"\)]+)"?\)|\{"?([^"\}]+)"?\})'
    )
    bracket_strip_re = re.compile(r'\["?[^"\]]+"?\]|\("?[^"\)]+"?\)|\{"?[^"\}]+["\}]')
    edge_re = re.compile(r"([A-Za-z0-9_]+)\s*(-->|-.->|==>)\s*([A-Za-z0-9_]+)")

    for line in mermaid_code.splitlines():
        s = line.strip()
        if not s or s.startswith(("flowchart", "graph", "sequenceDiagram", "mindmap", "%%")):
            continue
        for nid, g1, g2, g3 in node_re.findall(s):
            nodes.setdefault(nid, (g1 or g2 or g3).strip())
        edge_line = bracket_strip_re.sub("", s)
        for src, arrow, dst in edge_re.findall(edge_line):
            nodes.setdefault(src, src)
            nodes.setdefault(dst, dst)
            edges.append((src, dst, "-" in arrow and "." in arrow))

    return list(nodes.items()), edges


def _draw_sketch_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    outline: tuple[int, int, int],
    fill: tuple[int, int, int],
    hand_drawn: bool,
) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=fill, outline=outline, width=2)
    if hand_drawn:
        # Subtle second offset stroke mimics hand-drawn pen trace without sacrificing legibility
        draw.rounded_rectangle(
            [x0 + 1, y0 + 1, x1 - 1, y1 + 1],
            radius=9,
            outline=outline,
            width=1,
        )


def render_diagram_to_rgba(
    *,
    diagram: DiagramSpec,
    font_path: Path,
    ink_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
    max_width_px: int = 920,
    hand_drawn: bool = True,
) -> Image.Image:
    """Render a grounded DiagramSpec into a clean handwritten-style illustration bitmap."""
    nodes, edges = _parse_mermaid_graph(diagram.mermaid_code)
    if not nodes:
        nodes = [(f"N{i + 1}", lbl) for i, lbl in enumerate(diagram.concept_labels[:6])] or [
            ("N1", diagram.title)
        ]

    # Layout in clean 2-column or vertical tiers so labels never overlap or clip
    cols = 2 if len(nodes) >= 4 else 1
    rows = (len(nodes) + cols - 1) // cols
    box_w = min(380, (max_width_px - 80) // cols)
    box_h = 56
    gap_x = 56
    gap_y = 44
    pad_x = 24
    pad_y = 24

    total_w = min(max_width_px, pad_x * 2 + cols * box_w + max(0, cols - 1) * gap_x)
    total_h = pad_y * 2 + rows * box_h + max(0, rows - 1) * gap_y + 12

    rgb = np.full((total_h, total_w, 3), 255, dtype=np.uint8)
    pil_rgb = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(pil_rgb)

    positions: dict[str, tuple[int, int, int, int]] = {}
    for idx, (nid, _label) in enumerate(nodes):
        r = idx // cols
        c = idx % cols
        x0 = pad_x + c * (box_w + gap_x)
        y0 = pad_y + r * (box_h + gap_y)
        x1 = x0 + box_w
        y1 = y0 + box_h
        positions[nid] = (x0, y0, x1, y1)

    # Draw edges first so nodes sit cleanly on top
    for src, dst, is_dashed in edges:
        if src not in positions or dst not in positions:
            continue
        sx0, sy0, sx1, sy1 = positions[src]
        dx0, dy0, dx1, dy1 = positions[dst]
        scx, scy = (sx0 + sx1) // 2, sy1
        dcx, dcy = (dx0 + dx1) // 2, dy0
        if scy >= dcy:
            scy = (sy0 + sy1) // 2
            dcy = (dy0 + dy1) // 2
            scx = sx1 if dx0 > sx0 else sx0
            dcx = dx0 if dx0 > sx0 else dx1

        line_color = accent_rgb if not is_dashed else (100, 116, 139)
        draw.line([(scx, scy), (dcx, dcy)], fill=line_color, width=2)
        # Arrowhead
        draw.polygon(
            [(dcx, dcy), (dcx - 5, dcy - 8), (dcx + 5, dcy - 8)],
            fill=line_color,
        )

    for _nid, _label in nodes:
        box = positions[_nid]
        _draw_sketch_rect(
            draw,
            box,
            outline=accent_rgb,
            fill=(248, 250, 255),
            hand_drawn=hand_drawn,
        )

    canvas_np = np.array(pil_rgb)
    for nid, label in nodes:
        x0, y0, x1, y1 = positions[nid]
        clipped = label[:34] + ("..." if len(label) > 34 else "")
        _shape_and_rasterize_line(
            text=clipped,
            primary_font_path=font_path,
            font_size=19,
            canvas=canvas_np,
            start_x=float(x0 + 12),
            baseline_y=float(y0 + 35),
            ink_rgb=ink_rgb,
        )

    alpha = np.where(np.all(canvas_np > 250, axis=2), 0, 255).astype(np.uint8)
    # Keep soft box fill opaque while page paper background shows through outside
    for x0, y0, x1, y1 in positions.values():
        alpha[y0 : y1 + 1, x0 : x1 + 1] = 255
    return Image.fromarray(np.dstack([canvas_np, alpha]), mode="RGBA")
