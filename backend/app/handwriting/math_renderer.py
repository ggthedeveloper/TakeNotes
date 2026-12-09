"""Dedicated Mathematical & Derivation Renderer using Matplotlib Mathtext."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image

from app.handwriting.registry import _shape_and_rasterize_line, get_math_fallback_font_path

matplotlib.use("Agg")


@dataclass(frozen=True)
class MathRenderResult:
    image: Image.Image  # RGBA image cropped cleanly to formula ink bounds
    rendered_mode: str  # "mathtext" | "unicode_fallback"
    warning: str | None = None


def _prepare_latex_for_mathtext(latex: str) -> str:
    """Normalize common LaTeX environments (e.g., matrices, display math) for mathtext."""
    text = latex.strip()
    if text.startswith("$$") and text.endswith("$$") and len(text) > 4:
        text = text[2:-2].strip()
    elif text.startswith("$") and text.endswith("$") and len(text) > 2:
        text = text[1:-1].strip()

    # Convert simple \begin{bmatrix}...\end{bmatrix} to bracketed compact notation if needed
    text = re.sub(r"\\begin\{[pbv]?matrix\}", "[", text)
    text = re.sub(r"\\end\{[pbv]?matrix\}", "]", text)
    text = text.replace(r"\cdot", r"\cdot ").replace(r"\implies", r"\Rightarrow")
    return text


def render_math_expression_rgba(
    *,
    latex: str,
    ink_rgb: tuple[int, int, int],
    font_size_pt: int = 16,
    dpi: int = 150,
    max_width_px: int = 900,
    fallback_font_path: Path | None = None,
) -> MathRenderResult:
    """Render LaTeX math into a crisp transparent RGBA PIL Image via Matplotlib mathtext."""
    prepared = _prepare_latex_for_mathtext(latex)
    hex_color = f"#{ink_rgb[0]:02x}{ink_rgb[1]:02x}{ink_rgb[2]:02x}"

    try:
        fig = Figure(figsize=(max(3.0, max_width_px / dpi), 1.4), dpi=dpi)
        canvas = FigureCanvasAgg(fig)
        fig.patch.set_alpha(0.0)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_axis_off()
        ax.patch.set_alpha(0.0)

        expr = (
            prepared
            if (prepared.startswith("$") and prepared.endswith("$"))
            else f"${prepared}$"
        )
        text_artist = ax.text(
            0.02,
            0.5,
            expr,
            fontsize=font_size_pt,
            color=hex_color,
            va="center",
            ha="left",
            math_fontfamily="cm",
        )
        buf = io.BytesIO()
        canvas.draw()
        bbox = text_artist.get_window_extent(renderer=canvas.get_renderer())
        # Resize canvas vertically to tight fit around the expression
        fig_w_px = max(int(bbox.width) + 28, 80)
        fig_h_px = max(int(bbox.height) + 20, 36)
        fig.set_size_inches(fig_w_px / dpi, fig_h_px / dpi)
        fig.savefig(
            buf,
            format="png",
            dpi=dpi,
            transparent=True,
            bbox_inches="tight",
            pad_inches=0.08,
        )
        buf.seek(0)
        with Image.open(buf) as pil_img:
            rendered = pil_img.convert("RGBA")
        if rendered.width > max_width_px:
            ratio = max_width_px / rendered.width
            rendered = rendered.resize(
                (max_width_px, max(12, int(rendered.height * ratio))),
                Image.Resampling.LANCZOS,
            )
        return MathRenderResult(image=rendered, rendered_mode="mathtext")
    except Exception as exc:
        # Clean fallback using Unicode math font via HarfBuzz + FreeType
        fb_font = fallback_font_path or get_math_fallback_font_path()
        w_px = min(max_width_px, max(240, len(latex) * 16 + 40))
        h_px = 54
        rgb_canvas = np.full((h_px, w_px, 3), 255, dtype=np.uint8)
        _shape_and_rasterize_line(
            text=latex,
            primary_font_path=fb_font,
            font_size=22,
            canvas=rgb_canvas,
            start_x=8.0,
            baseline_y=36.0,
            ink_rgb=ink_rgb,
        )
        # Convert white background to transparent RGBA
        alpha = np.where(np.all(rgb_canvas > 245, axis=2), 0, 255).astype(np.uint8)
        rgba = np.dstack([rgb_canvas, alpha])
        return MathRenderResult(
            image=Image.fromarray(rgba, mode="RGBA"),
            rendered_mode="unicode_fallback",
            warning=f"Fallback Unicode math layout used ({type(exc).__name__}).",
        )
