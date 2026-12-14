"""Comprehensive unit and real-artifact integration tests for Phase 5 Handwriting Engine."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
import uharfbuzz as hb
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import BadRequestError
from app.db.base import Base
from app.db.models.handwriting import HandwritingJob, HandwritingProfile
from app.db.models.user import User
from app.handwriting.extractor import process_and_extract_samples
from app.handwriting.font_builder import compile_personalized_ttf, validate_compiled_ttf
from app.handwriting.math_renderer import render_math_expression_rgba
from app.handwriting.registry import (
    FONTS_DIR,
    get_ready_made_font,
    list_ready_made_fonts,
    render_font_preview_png,
    segment_font_script_runs,
    shape_harfbuzz_run,
)
from app.handwriting.renderer import (
    HandwritingRenderConfig,
    HandwrittenDocumentRenderer,
    _format_section_heading,
)
from app.handwriting.templates import (
    generate_filled_sample_png_for_font,
    generate_template_pdf,
)
from app.jobs.runner import mark_interrupted_jobs_failed
from app.notes.schemas import (
    ContentBlock,
    DiagramSpec,
    LectureNotesDocument,
    NotesSection,
    SolvedProblemData,
)


def test_ready_made_font_registry_licenses_and_previews() -> None:
    fonts = list_ready_made_fonts()
    assert len(fonts) == 6
    expected_ids = {
        "neat_student",
        "natural_classroom",
        "clean_cursive",
        "compact_handwriting",
        "organized_academic",
        "mathematical_notes",
    }
    assert {f.font_id for f in fonts} == expected_ids

    for font in fonts:
        assert font.font_file.exists()
        assert font.license_file.exists()
        assert font.license_name in {"SIL Open Font License 1.1", "Apache License 2.0"}
        assert font.supported_glyphs > 150
        assert font.is_active is True

    academic = get_ready_made_font("organized_academic")
    assert academic is not None
    assert academic.supports_devanagari is True
    assert "hi" in academic.supported_languages

    preview = render_font_preview_png(font_path=academic.font_file, title=academic.font_name)
    assert preview[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(preview) > 3000


def test_sample_templates_pdf_for_english_hindi_and_hinglish() -> None:
    for lang in ("en", "hi", "hinglish"):
        pdf = generate_template_pdf(lang)
        assert pdf[:5] == b"%PDF-"
        assert len(pdf) > 2000


def test_sample_upload_rejects_bad_corrupted_lowres_blurry_and_empty_inputs(
    tmp_path: Path,
) -> None:
    # 1. Empty upload
    with pytest.raises(BadRequestError):
        process_and_extract_samples(
            uploads=[("empty.png", b"")],
            language="en",
            glyph_output_dir=tmp_path / "g1",
        )

    # 2. Invalid magic bytes / spoofed extension
    with pytest.raises(BadRequestError):
        process_and_extract_samples(
            uploads=[("evil.png", b"#!/bin/sh\nrm -rf /\n")],
            language="en",
            glyph_output_dir=tmp_path / "g2",
        )

    # 3. Low resolution image
    small = np.full((200, 200, 3), 255, dtype=np.uint8)
    ok, buf = cv2.imencode(".png", small)
    assert ok
    with pytest.raises(BadRequestError, match="resolution"):
        process_and_extract_samples(
            uploads=[("small.png", buf.tobytes())],
            language="en",
            glyph_output_dir=tmp_path / "g3",
        )

    # 4. Completely flat / low contrast blurry page
    blur = np.full((1200, 900, 3), 240, dtype=np.uint8)
    ok, buf_blur = cv2.imencode(".png", blur)
    assert ok
    with pytest.raises(BadRequestError, match="blurry or low contrast"):
        process_and_extract_samples(
            uploads=[("blur.png", buf_blur.tobytes())],
            language="en",
            glyph_output_dir=tmp_path / "g4",
        )


def test_real_sample_extraction_and_ttf_compilation_integration(tmp_path: Path) -> None:
    """Real end-to-end integration: filled A4 sheet -> OpenCV -> FontTools TTF -> HarfBuzz/FT."""
    sample_png = generate_filled_sample_png_for_font(
        language="en",
        font_path=str(FONTS_DIR / "PatrickHand-Regular.ttf"),
    )
    report = process_and_extract_samples(
        uploads=[("filled_sheet.png", sample_png)],
        language="en",
        glyph_output_dir=tmp_path / "glyphs",
    )
    assert len(report.extracted_glyphs) >= 75
    assert report.sample_quality_score > 0.7

    ttf_out = tmp_path / "custom_v1.ttf"
    compiled = compile_personalized_ttf(
        profile_name="User Test Font",
        language="en",
        version_number=1,
        glyph_records=[
            (g.character, g.variant_index, g.glyph_file_path)
            for g in report.extracted_glyphs
        ],
        output_ttf_path=ttf_out,
    )
    assert compiled.is_valid is True
    assert validate_compiled_ttf(ttf_out, ["A", "b", "5"]) is True
    assert compiled.coverage_ratio >= 0.9

    # Missing glyph reporting must NOT fabricate Devanagari coverage from an English sample
    compiled_hi_check = compile_personalized_ttf(
        profile_name="Partial Hindi Check",
        language="hi",
        version_number=1,
        glyph_records=[
            (g.character, g.variant_index, g.glyph_file_path)
            for g in report.extracted_glyphs[:15]
        ],
        output_ttf_path=tmp_path / "partial_hi.ttf",
    )
    assert compiled_hi_check.coverage_ratio < 0.3
    assert "क" in compiled_hi_check.missing_characters


def test_handwritten_renderer_math_diagrams_languages_determinism_and_multipage() -> None:
    rich_sections = [
        NotesSection(
            section_id=f"s-{idx}",
            title=f"Topic {idx}: Linear Operators & Devanagari विज्ञान",
            sequence_number=idx,
            summary="Preserves teaching sequence with equations and diagrams.",
            blocks=[
                ContentBlock(
                    block_id=f"b-{idx}-def",
                    block_type="definition",
                    title="Eigenvalue",
                    text="Scalar lambda where A v = lambda v. Hinglish: Yeh scaling factor है.",
                ),
                ContentBlock(
                    block_id=f"b-{idx}-eq",
                    block_type="equation",
                    title="Integral Identity",
                    latex=r"\sum_{k=1}^n k = \frac{n(n+1)}{2}",
                ),
                ContentBlock(
                    block_id=f"b-{idx}-sol",
                    block_type="solved_problem",
                    title="Numeric Evaluation",
                    solved_problem=SolvedProblemData(
                        problem_statement="Compute sum for n = 4",
                        steps=["4 * (4 + 1) / 2 = 10"],
                        final_answer="10",
                    ),
                ),
                ContentBlock(
                    block_id=f"b-{idx}-diag",
                    block_type="diagram_spec",
                    title="Concept Map",
                    diagram=DiagramSpec(
                        diagram_id=f"d-{idx}",
                        title="Matrix Decomposition",
                        mermaid_code='flowchart TD\n  A["Matrix A"] --> B["Eigenvalues"]',
                    ),
                ),
                ContentBlock(
                    block_id=f"b-{idx}-para",
                    block_type="paragraph",
                    text="Detailed explanation repeated across enough text lines " * 12,
                ),
            ],
        )
        for idx in (1, 2, 3, 4)
    ]

    doc = LectureNotesDocument(
        title="Comprehensive Mathematics & Hindi Notes",
        subtitle="Phase 5 Renderer Verification",
        overview="Covers integrals, diagrams, and Devanagari shaping विज्ञान और गणित.",
        sections=rich_sections,
    )

    renderer = HandwrittenDocumentRenderer()

    # Deterministic rendering: identical config -> identical PNG bytes
    cfg = HandwritingRenderConfig(
        font_id="neat_student",
        page_style="ruled",
        page_size="A4",
        pen_color="blue_ballpoint",
        deterministic_seed=123,
    )
    out1 = renderer.render(document=doc, config=cfg)
    out2 = renderer.render(document=doc, config=cfg)
    assert out1.page_count >= 2
    assert out1.pages_png == out2.pages_png
    assert out1.pdf_bytes[:5] == b"%PDF-"
    assert out1.fallback_report["math_expressions_rendered"] >= 4
    assert out1.fallback_report["diagrams_rendered"] >= 4
    # Since primary font (neat_student / PatrickHand) lacks Devanagari, explicit fallback logged!
    assert out1.fallback_report["fallback_glyph_events"] > 0
    assert "Kalam-Regular.ttf" in out1.fallback_report["fallback_fonts_used"]

    # Clean mode (all variation disabled) & other paper templates
    for style in ("plain", "grid", "dotted"):
        styled = renderer.render(
            document=doc,
            config=HandwritingRenderConfig(
                font_id="organized_academic",
                page_style=style,  # type: ignore[arg-type]
                pen_color="black_ink",
                natural_variation_enabled=False,
            ),
            max_pages=1,
        )
        assert styled.page_count == 1
        assert styled.pages_png[0][:8] == b"\x89PNG\r\n\x1a\n"


def test_math_renderer_supports_complex_latex_and_unicode_fallback() -> None:
    res = render_math_expression_rgba(
        latex=r"\int_0^\infty e^{-x^2}\,dx = \frac{\sqrt{\pi}}{2}",
        ink_rgb=(24, 58, 138),
    )
    assert res.rendered_mode == "mathtext"
    assert res.image.width > 40 and res.image.height > 20


def test_startup_recovers_interrupted_handwriting_jobs() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        user = User(name="Ada", email="ada_hw@example.com", hashed_password="x", is_active=True)
        db.add(user)
        db.flush()
        prof = HandwritingProfile(user_id=user.id, profile_name="Ada", language="en")
        db.add(prof)
        db.flush()
        job = HandwritingJob(
            user_id=user.id,
            profile_id=prof.id,
            job_type="font_generation",
            status="generating_font",
            progress=40,
            created_at=datetime.now(UTC),
        )
        db.add(job)
        db.commit()

        assert mark_interrupted_jobs_failed(db) == 1
        db.refresh(job)
        assert job.status == "failed"
        assert job.error_code == "interrupted_by_restart"


def test_hindi_script_segmentation_shaping_and_heading_dedup() -> None:
    kalam = get_ready_made_font("organized_academic")
    mixed = "Definition (अभिलक्षणिक समीकरण)"
    runs = segment_font_script_runs(text=mixed, primary_font_path=kalam.font_file)
    deva_runs = [(chunk, tag) for _fp, chunk, tag, _fb in runs if tag == "Deva"]
    assert [chunk for chunk, _tag in deva_runs] == ["अभिलक्षणिक", "समीकरण"]

    blob = hb.Blob.from_file_path(str(kalam.font_file))
    face = hb.Face(blob)
    hb_font = hb.Font(face)

    # Without explicit Deva script tag, mixed/default shaping misses Indic reordering/ligatures.
    buf_deva = shape_harfbuzz_run(hb_font, "अभिलक्षणिक", "Deva")
    assert len(buf_deva.glyph_infos) < len("अभिलक्षणिक")
    # First Devanagari cluster stays index 0 ('अ'), while short-i + 'भ' reorders within cluster 1.
    gids_deva = [info.codepoint for info in buf_deva.glyph_infos]
    assert len(gids_deva) == 8

    # Duplicate heading numbering must not be prefixed twice.
    assert _format_section_heading(1, "1. आइगेनमान") == "1. आइगेनमान"
    assert _format_section_heading(2, "2.1 Eigenvalues") == "2.1 Eigenvalues"
    assert _format_section_heading(3, "Basis and Dimension") == "3. Basis and Dimension"


def test_handwritten_renderer_full_document_sections_and_strict_pagination() -> None:
    from app.notes.schemas import FormulaSheetEntry, GlossaryEntry, TableOfContentsItem

    doc = LectureNotesDocument(
        title="Multipage Handwriting Completeness Test — Very Long Title Spanning Width Safely",
        subtitle="Full Overview, Definitions, Derivations, Long Tables & Formula Sheet",
        overview=(
            "Core overview section verifying introductory summary never gets lost across pages."
        ),
        learning_objectives=[
            "Objective 1: Master vector spaces and eigenvalues.",
            "Objective 2: Verify formula sheet and glossary pagination.",
        ],
        table_of_contents=[
            TableOfContentsItem(
                section_id="sec-1",
                title="Linear Systems & Long Tokens",
                sequence_number=1,
                start_time=0.0,
                end_time=120.0,
            ),
            TableOfContentsItem(
                section_id="sec-2",
                title="Eigenvalues & Spectral Theorem",
                sequence_number=2,
                start_time=120.0,
                end_time=240.0,
            ),
        ],
        sections=[
            NotesSection(
                section_id=f"sec-{idx}",
                title=f"Section {idx}: Detailed Concepts",
                sequence_number=idx,
                summary="Comprehensive walkthrough with equations and comparison table.",
                blocks=[
                    ContentBlock(
                        block_id=f"d-{idx}",
                        block_type="definition",
                        title="Definition: Characteristic Polynomial",
                        text="LongUnbrokenSuperTokenWithoutSpacesThatMustWrapCleanlyAcrossLines "
                        + ("Explains invariant subspaces and spectral roots. " * 6),
                    ),
                    ContentBlock(
                        block_id=f"eq-{idx}",
                        block_type="equation",
                        title="Characteristic Equation",
                        latex=r"\det(A - \lambda I) = 0",
                        variables={"A": "Square matrix", "lambda": "Eigenvalue scalar"},
                    ),
                    ContentBlock(
                        block_id=f"drv-{idx}",
                        block_type="derivation",
                        title="Derivation: Trace & Determinant",
                        steps=[
                            (
                                "Consider $A\\mathbf{v} = \\lambda\\mathbf{v}$ for "
                                "nonzero $\\mathbf{v}$."
                            ),
                            "Rewrite as $(A - \\lambda I)\\mathbf{v} = 0$.",
                            "Therefore $\\det(A - \\lambda I) = 0$.",
                        ],
                    ),
                    ContentBlock(
                        block_id=f"tbl-{idx}",
                        block_type="comparison_table",
                        title="Comparison Without 26-Char Truncation",
                        table_headers=["Property Name (Complete Header Text)", "Spectral Behavior"],
                        table_rows=[
                            [
                                (
                                    "Distinct Eigenvalues Guarantee Diagonalizability "
                                    "Over Real or Complex Fields"
                                ),
                                "Sum of eigenvalues equals trace of matrix A.",
                            ]
                        ],
                    ),
                ],
            )
            for idx in (1, 2)
        ],
        formula_sheet=[
            FormulaSheetEntry(
                equation_id=f"f-{idx}",
                name=f"Formula {idx}: Eigenrelation Identity",
                latex=r"A\mathbf{v} = \lambda\mathbf{v}",
            )
            for idx in range(1, 5)
        ],
        glossary=[
            GlossaryEntry(
                definition_id="g-1",
                term="Eigenspace",
                definition="Kernel of (A - lambda I) corresponding to eigenvalue lambda.",
            )
        ],
    )

    renderer = HandwrittenDocumentRenderer()
    full = renderer.render(document=doc, config=HandwritingRenderConfig(font_id="neat_student"))
    assert full.page_count >= 2
    assert len(full.pages_png) == full.page_count
    assert full.fallback_report["math_expressions_rendered"] >= 6

    clamped = renderer.render(
        document=doc,
        config=HandwritingRenderConfig(font_id="neat_student"),
        max_pages=1,
    )
    assert clamped.page_count == 1
    assert len(clamped.pages_png) == 1
