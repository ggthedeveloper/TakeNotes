"""Unit and integration tests for Phase 6 Multi-Format Export Engines & Validation."""

from __future__ import annotations

import io
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image
from sqlalchemy.orm import Session

from app.db.models.export import DocumentExport
from app.db.models.notes import NotesDocument
from app.db.models.user import User
from app.exports.html_exporter import export_standalone_html
from app.exports.pdf_renderer import (
    THEME_PALETTES,
    render_handwritten_export,
    render_playlist_separate_lectures_zip,
    render_professional_pdf,
    validate_pdf_bytes,
)
from app.exports.schemas import ExportConfiguration, filter_notes_document_sections
from app.exports.text_converters import (
    convert_notes_to_markdown,
    convert_notes_to_txt,
    export_svg_package,
)
from app.jobs.runner import mark_interrupted_jobs_failed
from app.notes.schemas import (
    ContentBlock,
    DiagramSpec,
    FormulaSheetEntry,
    GlossaryEntry,
    LectureNotesDocument,
    NotesSection,
    SolvedProblemData,
    SourceReference,
    TableOfContentsItem,
)


def _sample_notes_document(*, xss: bool = False, playlist: bool = False) -> LectureNotesDocument:
    sec1_title = "Gauss's Law & Flux" if not xss else '<script>alert("xss")</script>Gauss Law'
    sec1_text = (
        "Electric flux equals enclosed charge over permittivity of free space."
        if not xss
        else 'Safe content <img src="javascript:alert(1)" onerror="alert(2)">'
    )
    return LectureNotesDocument(
        title="Electromagnetism & Thermodynamics Masterclass",
        subtitle="Comprehensive Engineering Notes",
        generation_mode="detailed",
        language="en",
        scope="playlist" if playlist else "lecture",
        overview="Derivation of Gauss law, entropy laws, and worked numerical examples.",
        learning_objectives=[
            "Apply Gauss law to spherical charge distributions.",
            "Evaluate thermodynamic work via PV integrals.",
        ],
        table_of_contents=[
            TableOfContentsItem(
                section_id="sec-1",
                title=sec1_title,
                sequence_number=1,
                start_time=12.0,
                end_time=240.0,
                lecture_title="Lecture 1: Electrostatics" if playlist else None,
            ),
            TableOfContentsItem(
                section_id="sec-2",
                title="First Law & Adiabatic Process",
                sequence_number=2,
                start_time=245.0,
                end_time=540.0,
                lecture_title="Lecture 2: Thermodynamics" if playlist else None,
            ),
        ],
        sections=[
            NotesSection(
                section_id="sec-1",
                title=sec1_title,
                sequence_number=1,
                lecture_id="lec-1" if playlist else None,
                lecture_title="Lecture 1: Electrostatics" if playlist else None,
                summary=sec1_text,
                start_time=12.0,
                end_time=240.0,
                blocks=[
                    ContentBlock(
                        block_id="b-1",
                        block_type="definition",
                        title="Electric Flux",
                        text=sec1_text,
                        source_references=[
                            SourceReference(
                                timestamp_label="00:12", start_time=12.0, end_time=35.0
                            )
                        ],
                    ),
                    ContentBlock(
                        block_id="b-2",
                        block_type="equation",
                        title="Gauss Law Integral",
                        latex=r"\oint \vec{E}\cdot d\vec{A} = \frac{Q_{enc}}{\varepsilon_0}",
                        variables={"E": "Electric field", "Q_enc": "Enclosed charge"},
                    ),
                    ContentBlock(
                        block_id="b-3",
                        block_type="diagram_spec",
                        title="Flux Symmetry",
                        diagram=DiagramSpec(
                            diagram_id="diag-1",
                            title="Gaussian Surface Flow",
                            diagram_type="flowchart",
                            mermaid_code="flowchart TD\nA[Enclosed Charge] --> B[Gaussian Sphere]",
                            caption="Choosing a Gaussian surface matching symmetry.",
                            concept_labels=["Enclosed Charge", "Gaussian Sphere"],
                        ),
                    ),
                ],
            ),
            NotesSection(
                section_id="sec-2",
                title="First Law & Adiabatic Process",
                sequence_number=2,
                lecture_id="lec-2" if playlist else None,
                lecture_title="Lecture 2: Thermodynamics" if playlist else None,
                summary="Energy conservation in closed thermodynamic systems.",
                start_time=245.0,
                end_time=540.0,
                blocks=[
                    ContentBlock(
                        block_id="b-4",
                        block_type="solved_problem",
                        title="Isobaric Expansion",
                        solved_problem=SolvedProblemData(
                            problem_statement="Find work done at P = 200 kPa for dV = 0.05 m^3.",
                            steps=["W = P * dV", "W = 200000 * 0.05 = 10000 J"],
                            final_answer="10.0 kJ",
                        ),
                    ),
                    ContentBlock(
                        block_id="b-5",
                        block_type="comparison_table",
                        title="Processes",
                        table_headers=["Process", "Constant Quantity"],
                        table_rows=[
                            ["Isothermal", "Temperature T"],
                            ["Adiabatic", "Entropy / Q=0"],
                        ],
                    ),
                ],
            ),
        ],
        formula_sheet=[
            FormulaSheetEntry(
                equation_id="eq-1",
                name="Gauss Flux",
                latex=r"\Phi_E = \frac{Q}{\varepsilon_0}",
            )
        ],
        glossary=[
            GlossaryEntry(
                definition_id="def-1",
                term="Permittivity",
                definition="Measure of electric polarizability of a dielectric.",
            )
        ],
    )


def test_professional_pdf_all_themes_page_sizes_margins_and_unicode() -> None:
    doc = _sample_notes_document()
    doc.sections[0].blocks.append(
        ContentBlock(
            block_id="b-hi",
            block_type="paragraph",
            title="Hindi Note",
            text="विद्युत फ्लक्स और गॉस का नियम महत्वपूर्ण है।",
        )
    )
    doc_id = uuid.uuid4()

    for theme in THEME_PALETTES:
        cfg = ExportConfiguration(
            document_id=doc_id,
            format="pdf",
            theme=theme,  # type: ignore[arg-type]
            watermark_text="LECTURENOTE CONF",
        )
        pdf_bytes, report = render_professional_pdf(doc=doc, config=cfg)
        pages = int(report["page_count"])
        assert pdf_bytes[:5] == b"%PDF-"
        assert pages >= 2
        assert report["valid"] is True
        assert report["blank_pages"] == []

    for psize, orient in [
        ("A4", "portrait"),
        ("A5", "landscape"),
        ("Letter", "portrait"),
        ("Legal", "portrait"),
        ("custom", "portrait"),
    ]:
        cfg = ExportConfiguration(
            document_id=doc_id,
            format="pdf",
            page_size=psize,  # type: ignore[arg-type]
            orientation=orient,  # type: ignore[arg-type]
            custom_width_mm=180.0,
            custom_height_mm=240.0,
        )
        pdf_bytes, report = render_professional_pdf(doc=doc, config=cfg)
        pages = int(report["page_count"])
        assert pages >= 1
        assert report["valid"] is True
        pdf = pdfium.PdfDocument(pdf_bytes)
        assert len(pdf) == pages
        w_pt, h_pt = pdf.get_page(0).get_size()
        if orient == "landscape":
            assert w_pt > h_pt
        else:
            assert h_pt > w_pt
        pdf.close()


def test_handwritten_pdf_and_png_configurable_dpi() -> None:
    doc = _sample_notes_document()
    doc_id = uuid.uuid4()

    hw_cfg = ExportConfiguration(
        document_id=doc_id,
        format="handwritten_pdf",
        ready_made_font_id="neat_student",
        notebook_style="ruled",
        pen_color="blue_ballpoint",
        page_size="A4",
    )
    pdf_bytes, fname, mime, pages, report = render_handwritten_export(doc=doc, config=hw_cfg)
    assert pdf_bytes[:5] == b"%PDF-"
    assert fname.endswith(".pdf")
    assert mime == "application/pdf"
    assert pages >= 1
    assert report["valid"] is True

    low_dpi = render_handwritten_export(
        doc=doc,
        config=ExportConfiguration(document_id=doc_id, format="png", dpi=96),
    )
    high_dpi = render_handwritten_export(
        doc=doc,
        config=ExportConfiguration(document_id=doc_id, format="png", dpi=240),
    )
    assert low_dpi[1].endswith(".png") or low_dpi[1].endswith(".zip")

    def _first_img_size(payload: bytes, filename: str) -> tuple[int, int]:
        if filename.endswith(".png"):
            with Image.open(io.BytesIO(payload)) as im:
                im.verify()
            with Image.open(io.BytesIO(payload)) as im2:
                return im2.size
        with zipfile.ZipFile(io.BytesIO(payload), "r") as zf:
            first_png = next(n for n in zf.namelist() if n.endswith(".png"))
            with Image.open(io.BytesIO(zf.read(first_png))) as im:
                return im.size

    w_low, _ = _first_img_size(low_dpi[0], low_dpi[1])
    w_high, _ = _first_img_size(high_dpi[0], high_dpi[1])
    assert w_high > w_low * 2


def test_html_xss_sanitization_markdown_txt_and_svg_exports() -> None:
    doc = _sample_notes_document(xss=True)
    cfg = ExportConfiguration(
        document_id=uuid.uuid4(),
        format="html",
        watermark_text="<img/onerror>",
    )

    html_out = export_standalone_html(doc, cfg)
    assert '<script>alert("xss")</script>' not in html_out
    assert '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;' in html_out
    assert "javascript:alert" not in html_out
    assert "Content-Security-Policy" in html_out
    assert "data-theme" in html_out
    assert "<svg" in html_out

    txt_out = convert_notes_to_txt(doc, cfg)
    assert "ELECTROMAGNETISM & THERMODYNAMICS MASTERCLASS" in txt_out
    assert "10.0 kJ" in txt_out
    assert "Permittivity" in txt_out

    md_out = convert_notes_to_markdown(doc, cfg)
    assert "# Electromagnetism & Thermodynamics Masterclass" in md_out
    assert "$$" in md_out
    assert "| Process | Constant Quantity |" in md_out

    svg_bytes, fname, mime, count = export_svg_package(doc, cfg)
    assert count == 1
    assert fname.endswith(".svg")
    assert mime == "image/svg+xml"
    parsed = ET.fromstring(svg_bytes.decode("utf-8"))
    assert parsed.tag.endswith("svg")


def test_section_filtering_and_playlist_separate_lectures_zip() -> None:
    playlist_doc = _sample_notes_document(playlist=True)
    cfg = ExportConfiguration(
        document_id=uuid.uuid4(),
        format="pdf",
        selected_sections=["sec-2"],
        playlist_separate_lectures=True,
    )
    filtered = filter_notes_document_sections(playlist_doc, cfg)
    assert len(filtered.sections) == 1
    assert filtered.sections[0].section_id == "sec-2"
    assert len(playlist_doc.sections) == 2

    all_cfg = ExportConfiguration(
        document_id=uuid.uuid4(),
        format="pdf",
        playlist_separate_lectures=True,
    )
    zip_bytes, report = render_playlist_separate_lectures_zip(
        doc=playlist_doc, config=all_cfg
    )
    assert len(report["lectures"]) == 2
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        pdf_names = [n for n in zf.namelist() if n.endswith(".pdf")]
        assert len(pdf_names) == 3
        for name in pdf_names:
            val = validate_pdf_bytes(zf.read(name))
            assert val["valid"] is True


def test_startup_recovery_marks_interrupted_document_exports_failed(db_session: Session) -> None:
    user = User(name="Recover User", email="recover_exp@example.com", hashed_password="x")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    doc = NotesDocument(
        user_id=user.id,
        title="Recovery Notes",
        generation_mode="detailed",
        language="en",
        status="completed",
        document_content=_sample_notes_document().model_dump(mode="json"),
        version=1,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    exp = DocumentExport(
        user_id=user.id,
        document_id=doc.id,
        format="pdf",
        configuration={},
        status="rendering_export",
        progress=30,
    )
    db_session.add(exp)
    db_session.commit()

    recovered = mark_interrupted_jobs_failed(db_session)
    assert recovered >= 1
    db_session.refresh(exp)
    assert exp.status == "failed"
    assert Path(str(Path(__file__))).exists()


def test_r12_svg_overview_width_and_handwriting_math_cleanup() -> None:
    from app.handwriting.renderer import _clean_inline_math_for_handwriting

    cleaned = _clean_inline_math_for_handwriting(
        r"Here $A\mathbf{v} = \lambda\mathbf{v}$ and $\det(A - \lambda I) = 0$."
    )
    assert "$" not in cleaned
    assert r"\mathbf" not in cleaned
    assert "Av = λv" in cleaned

    long_title_doc = LectureNotesDocument(
        title="Hindi Hinglish Eigenvalues — Very Long Course Documentation Header",
        sections=[],
    )
    raw_svg, fname, mime, count = export_svg_package(
        long_title_doc,
        ExportConfiguration(document_id=uuid.uuid4(), format="svg"),
    )
    assert fname == "document_overview.svg"
    assert mime == "image/svg+xml"
    assert count == 1
    assert 'width="288"' not in raw_svg.decode("utf-8")

    prefixed_doc = LectureNotesDocument(
        title="Prefix Dedup Notes",
        sections=[
            {
                "section_id": "s1",
                "sequence_number": 1,
                "title": "Eigenvalues",
                "blocks": [
                    {
                        "block_id": "b1",
                        "block_type": "definition",
                        "title": "Definition: Eigenvalue",
                        "text": "Scalar lambda such that Av = lambda v.",
                    },
                    {
                        "block_id": "b2",
                        "block_type": "derivation",
                        "title": "Derivation: Characteristic Equation",
                        "steps": ["det(A - lambda I) = 0"],
                    },
                ],
            }
        ],
    )
    cfg = ExportConfiguration(document_id=uuid.uuid4(), format="markdown")
    md_out = convert_notes_to_markdown(prefixed_doc, cfg)
    txt_out = convert_notes_to_txt(prefixed_doc, cfg)
    assert "Definition — Definition:" not in md_out
    assert "Derivation: Derivation:" not in md_out
    assert "> **Definition — Eigenvalue**" in md_out
    assert "**Derivation: Characteristic Equation**" in md_out
    assert "[DEFINITION] Definition:" not in txt_out
    assert "[DERIVATION] Derivation:" not in txt_out
    assert "[DEFINITION] Eigenvalue:" in txt_out
    assert "[DERIVATION] Characteristic Equation:" in txt_out


def test_handwritten_preview_reports_true_multipage_count(db_session: Session, tmp_path) -> None:
    from sqlalchemy.orm import sessionmaker

    from app.core.config import Settings
    from app.services.export_service import ExportService

    user = User(name="Preview User", email="preview_hw@example.com", hashed_password="x")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    multi_doc = _sample_notes_document(playlist=True)
    # Expand content + formula sheet so handwritten output spans multiple pages
    multi_doc = multi_doc.model_copy(
        update={
            "learning_objectives": ["Understand basis", "Compute eigenvectors"],
            "sections": [
                sec.model_copy(
                    update={
                        "summary": "Detailed handwritten explanation. " * 25,
                    }
                )
                for sec in multi_doc.sections
            ],
        }
    )
    row = NotesDocument(
        user_id=user.id,
        title="Multipage HW Preview Doc",
        generation_mode="detailed",
        language="en",
        status="completed",
        document_content=multi_doc.model_dump(mode="json"),
        version=1,
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)

    SessionLocal = sessionmaker(bind=db_session.get_bind())
    svc = ExportService(
        db_session,
        session_factory=SessionLocal,
        settings=Settings(EXPORTS_STORAGE_DIR=str(tmp_path)),
    )
    preview = svc.generate_preview(
        user_id=user.id,
        config=ExportConfiguration(document_id=row.id, format="handwritten_pdf"),
    )
    assert preview.page_count >= 2
    assert preview.preview_base64 is not None
