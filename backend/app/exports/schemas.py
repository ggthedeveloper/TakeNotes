"""Reusable ExportConfiguration schema and section-filtering utilities."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.notes.schemas import LectureNotesDocument

ExportFormat = Literal[
    "pdf",
    "handwritten_pdf",
    "html",
    "markdown",
    "txt",
    "png",
    "svg",
]

PdfTheme = Literal[
    "academic",
    "minimal",
    "modern",
    "exam_notes",
    "textbook",
    "research_notes",
]

ExportPageSize = Literal["A4", "A5", "Letter", "Legal", "custom"]
ExportOrientation = Literal["portrait", "landscape"]


class ExportMarginsMm(BaseModel):
    top: float = Field(default=20.0, ge=5.0, le=60.0)
    right: float = Field(default=18.0, ge=5.0, le=60.0)
    bottom: float = Field(default=20.0, ge=5.0, le=60.0)
    left: float = Field(default=20.0, ge=5.0, le=60.0)


class ExportConfiguration(BaseModel):
    """Complete validated configuration controlling Phase 6 multi-format exports."""

    document_id: UUID
    format: ExportFormat = "pdf"
    theme: PdfTheme = "academic"
    page_size: ExportPageSize = "A4"
    orientation: ExportOrientation = "portrait"
    custom_width_mm: float = Field(default=210.0, ge=80.0, le=500.0)
    custom_height_mm: float = Field(default=297.0, ge=80.0, le=700.0)
    margins: ExportMarginsMm = Field(default_factory=ExportMarginsMm)
    language: str = Field(default="en", min_length=2, max_length=16)

    # Handwriting integration options
    handwriting_profile_id: str | None = None
    ready_made_font_id: str = "neat_student"
    font_size: int = Field(default=11, ge=8, le=32)
    handwriting_font_size: int = Field(default=26, ge=16, le=44)
    line_spacing: float = Field(default=1.45, ge=1.1, le=2.4)
    pen_color: Literal["blue_ballpoint", "black_ink", "red_pen", "green_pen", "custom"] = (
        "blue_ballpoint"
    )
    custom_pen_hex: str = "#183a8a"
    notebook_style: Literal["ruled", "plain", "grid", "dotted", "custom"] = "ruled"
    natural_variation_enabled: bool = True
    dpi: int = Field(default=150, ge=96, le=300)

    # Structural & page furniture options
    include_cover: bool = True
    include_toc: bool = True
    include_page_numbers: bool = True
    include_headers: bool = True
    include_footers: bool = True
    include_source_references: bool = True
    include_formula_sheet: bool = True
    include_glossary: bool = True
    section_numbering: bool = True
    watermark_text: str | None = Field(default=None, max_length=60)
    background_template: Literal["clean", "cream", "ruled", "grid"] = "clean"
    selected_sections: list[str] = Field(default_factory=list)
    playlist_separate_lectures: bool = False

    @model_validator(mode="after")
    def _validate_custom_dimensions(self) -> ExportConfiguration:
        if self.language not in {"en", "hi", "hinglish"}:
            raise ValueError("Language must be one of 'en', 'hi', or 'hinglish'.")
        return self


def filter_notes_document_sections(
    doc: LectureNotesDocument,
    config: ExportConfiguration,
) -> LectureNotesDocument:
    """Return a non-mutating LectureNotesDocument filtered to selected_sections if specified."""
    if not config.selected_sections:
        return doc

    wanted = set(config.selected_sections)
    filtered_sections = [s for s in doc.sections if s.section_id in wanted]
    if not filtered_sections:
        filtered_sections = list(doc.sections)

    renumbered = [
        sec.model_copy(update={"sequence_number": idx})
        for idx, sec in enumerate(filtered_sections, start=1)
    ]
    filtered_toc = [
        item.model_copy(update={"sequence_number": sec.sequence_number})
        for sec, item in zip(
            renumbered,
            [t for t in doc.table_of_contents if t.section_id in wanted],
            strict=False,
        )
    ]
    if len(filtered_toc) != len(renumbered):
        from app.notes.schemas import TableOfContentsItem

        filtered_toc = [
            TableOfContentsItem(
                section_id=sec.section_id,
                title=sec.title,
                sequence_number=sec.sequence_number,
                start_time=sec.start_time,
                end_time=sec.end_time,
                lecture_title=sec.lecture_title,
            )
            for sec in renumbered
        ]

    return doc.model_copy(
        update={
            "sections": renumbered,
            "table_of_contents": filtered_toc,
        }
    )
