"""Regression tests for RC-2.1 native PDF academic document ingestion."""

from __future__ import annotations

import hashlib
import io

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.exceptions import BadRequestError
from app.transcripts.pdf_extractor import extract_pdf_document


def _make_multipage_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle("Synthetic Hydrology Paper")
    c.drawString(72, 720, "Page One Introduction: Urban Runoff and Curve Number")
    c.drawString(72, 690, "Equation: Q = (P - Ia)^2 / (P - Ia + S) where Ia = 0.18S.")
    c.showPage()
    c.drawString(72, 720, "Page Two Table Summary: Metric Comparison")
    c.drawString(72, 690, "Model | F1 | AP | Brier")
    c.drawString(72, 670, "XGBoost | 0.958 | 0.998 | 0.020")
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_near_duplicate_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle("Synthetic Hydrology Paper Springer Format")
    c.drawString(72, 720, "Page One Introduction: Urban Runoff and Curve Number")
    c.drawString(72, 690, "Equation: Q = (P - Ia)^2 / (P - Ia + S) where Ia = 0.18S.")
    c.drawString(72, 660, "Model | F1 | AP | Brier")
    c.drawString(72, 640, "XGBoost | 0.958 | 0.998 | 0.020")
    c.drawString(72, 610, "Formatted in two-column Springer layout.")
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_image_only_pdf_bytes() -> bytes:
    # 1x1 PNG pixel embedded in a PDF page with zero text operators.
    from PIL import Image

    img_buf = io.BytesIO()
    Image.new("RGB", (10, 10), color="white").save(img_buf, format="PNG")
    img_buf.seek(0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawImage(ImageReader(img_buf), 72, 600, width=100, height=100)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_encrypted_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    enc = StandardEncryption("secret123", "owner123")
    c = canvas.Canvas(buf, pagesize=letter, encrypt=enc)
    c.drawString(72, 720, "Encrypted academic content.")
    c.showPage()
    c.save()
    return buf.getvalue()


def _register_and_login(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "name": "Beta Tester"},
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_pdf_extractor_multipage_math_table_and_errors() -> None:
    pdf_bytes = _make_multipage_pdf_bytes()
    res = extract_pdf_document(
        pdf_bytes,
        filename="../../unsafe/paper.pdf",
        max_bytes=5 * 1024 * 1024,
    )
    assert res.filename == "paper.pdf"
    assert res.page_count == 2
    assert res.file_sha256 == hashlib.sha256(pdf_bytes).hexdigest()
    assert any("Q = (P - Ia)^2" in s.text for s in res.segments)
    assert any("XGBoost | 0.958" in s.text for s in res.segments)
    assert any(int(s.start_time) == 1 for s in res.segments)
    assert any(int(s.start_time) == 2 for s in res.segments)

    with pytest.raises(BadRequestError, match="empty"):
        extract_pdf_document(b"", filename="empty.pdf", max_bytes=1024)

    with pytest.raises(BadRequestError, match="maximum allowed size"):
        extract_pdf_document(pdf_bytes, filename="big.pdf", max_bytes=100)

    with pytest.raises(BadRequestError, match="not a valid PDF"):
        extract_pdf_document(b"not a pdf at all", filename="fake.pdf", max_bytes=1024)

    with pytest.raises(BadRequestError, match="corrupted"):
        extract_pdf_document(b"%PDF-1.4\n%%corrupted", filename="broken.pdf", max_bytes=1024)

    with pytest.raises(BadRequestError, match="Password-protected|encrypted"):
        extract_pdf_document(
            _make_encrypted_pdf_bytes(),
            filename="locked.pdf",
            max_bytes=5 * 1024 * 1024,
        )

    with pytest.raises(BadRequestError, match="OCR"):
        extract_pdf_document(
            _make_image_only_pdf_bytes(),
            filename="scanned.pdf",
            max_bytes=5 * 1024 * 1024,
        )


def test_pdf_extractor_strips_soft_hyphens_and_preserves_real_hyphens() -> None:
    from app.transcripts.pdf_extractor import _clean_page_text

    raw = "hydro\x02dynamic and conse\x02\nquences for flood-risk and physics-based models"
    cleaned = _clean_page_text(raw)
    assert "hydrodynamic" in cleaned
    assert "consequences" in cleaned
    assert "flood-risk" in cleaned
    assert "physics-based" in cleaned
    assert "\x02" not in cleaned
    assert "\xad" not in cleaned


def test_authenticated_pdf_upload_rag_citations_duplicates_and_isolation(
    client: TestClient,
) -> None:
    # Unauthenticated rejection
    pdf_bytes = _make_multipage_pdf_bytes()
    unauth = client.post(
        "/api/v1/sources/manual/upload",
        data={"title": "Unauth Paper", "language": "en", "transcript_format": "pdf"},
        files={"file": ("paper.pdf", pdf_bytes, "application/pdf")},
    )
    assert unauth.status_code == 401

    headers_a = _register_and_login(client, "pdf_owner_a@example.com")
    headers_b = _register_and_login(client, "pdf_owner_b@example.com")

    # Wrong MIME rejection
    bad_mime = client.post(
        "/api/v1/sources/manual/upload",
        headers=headers_a,
        data={"title": "Bad MIME", "language": "en", "transcript_format": "pdf"},
        files={"file": ("paper.pdf", pdf_bytes, "image/png")},
    )
    assert bad_mime.status_code == 400

    # Upload first PDF and create course
    up1 = client.post(
        "/api/v1/sources/manual/upload",
        headers=headers_a,
        data={
            "title": "Hydrology Paper V1",
            "new_project_title": "Hydrology Course",
            "language": "en",
            "transcript_format": "pdf",
        },
        files={"file": ("hydrology_v1.pdf", pdf_bytes, "application/pdf")},
    )
    assert up1.status_code == 201, up1.text
    s1 = up1.json()
    assert s1["source_type"] == "pdf_document"
    assert s1["document_filename"] == "hydrology_v1.pdf"
    assert s1["page_count"] == 2
    assert s1["file_sha256"] == hashlib.sha256(pdf_bytes).hexdigest()
    assert s1["duplicate_status"] == "none"
    project_id = s1["project_id"]

    # Exact duplicate upload -> detected, not rejected or merged
    up_exact = client.post(
        "/api/v1/sources/manual/upload",
        headers=headers_a,
        data={
            "title": "Hydrology Paper Exact Copy",
            "project_id": project_id,
            "language": "en",
            "transcript_format": "pdf",
        },
        files={"file": ("hydrology_copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_exact.status_code == 201, up_exact.text
    s_exact = up_exact.json()
    assert s_exact["duplicate_status"] == "exact_duplicate"
    assert s1["id"] in s_exact["duplicate_source_ids"]
    assert s_exact["id"] != s1["id"]

    # Near-duplicate upload -> detected separately and retained
    near_bytes = _make_near_duplicate_pdf_bytes()
    up_near = client.post(
        "/api/v1/sources/manual/upload",
        headers=headers_a,
        data={
            "title": "Hydrology Paper Springer",
            "project_id": project_id,
            "language": "en",
            "transcript_format": "pdf",
        },
        files={"file": ("hydrology_springer.pdf", near_bytes, "application/pdf")},
    )
    assert up_near.status_code == 201, up_near.text
    s_near = up_near.json()
    assert s_near["duplicate_status"] == "near_duplicate"
    assert s1["id"] in s_near["near_duplicate_source_ids"]
    assert s_near["id"] != s1["id"]

    # Cross-user ownership protection
    cross_get = client.get(f"/api/v1/sources/{s1['id']}", headers=headers_b)
    assert cross_get.status_code == 403

    # RAG retrieval with page metadata
    ret = client.post(
        "/api/v1/rag/retrieve",
        headers=headers_a,
        json={"query": "XGBoost 0.958 Brier", "mode": "lexical", "top_k": 5},
    )
    assert ret.status_code == 200, ret.text
    items = ret.json()["results"]
    assert len(items) >= 1
    assert any(it["source_type"] == "pdf_document" and it["page_start"] in (1, 2) for it in items)

    # Cross-user RAG isolation
    ret_b = client.post(
        "/api/v1/rag/retrieve",
        headers=headers_b,
        json={"query": "XGBoost 0.958 Brier", "mode": "lexical", "top_k": 5},
    )
    assert ret_b.status_code == 200
    assert ret_b.json()["total_results"] == 0

    # Evidence-based abstention for missing target measurement details (RC-2.3)
    ask_depth = client.post(
        "/api/v1/rag/ask",
        headers=headers_a,
        json={
            "query": "What was the exact flood depth recorded for the grid cell?",
            "mode": "hybrid",
            "top_k": 5,
            "allow_external_transmission": False,
        },
    )
    assert ask_depth.status_code == 200, ask_depth.text
    assert ask_depth.json()["insufficient_evidence"] is True
    assert ask_depth.json()["citations"] == []

    # Answerable query returns multi-fact grounded mock answer with PDF page citation
    ask_ok = client.post(
        "/api/v1/rag/ask",
        headers=headers_a,
        json={
            "query": "What were the XGBoost F1 and Brier score?",
            "mode": "hybrid",
            "top_k": 5,
            "allow_external_transmission": False,
        },
    )
    assert ask_ok.status_code == 200, ask_ok.text
    ok_data = ask_ok.json()
    assert ok_data["insufficient_evidence"] is False
    assert "0.958" in ok_data["answer_text"]
    assert any(c["timestamp_label"].startswith("p.") for c in ok_data["citations"])


def test_study_generator_requested_count_fig_abbrev_and_pdf_page_labels(
    client: TestClient,
) -> None:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for page in range(1, 5):
        c.drawString(72, 720, f"Page {page} Analysis: Fig. {page} summarizes urban runoff.")
        c.drawString(72, 695, f"Section {page}.1 uses Curve Number CN = 82 and Ia = 0.18S.")
        c.drawString(72, 670, f"Section {page}.2 evaluates XGBoost F1 = 0.958 on test events.")
        c.drawString(72, 645, f"Section {page}.3 notes drainage deficit Qe = max(0, Q - Cd).")
        c.showPage()
    c.save()
    rich_pdf = buf.getvalue()

    headers = _register_and_login(client, "study_pdf@example.com")
    up = client.post(
        "/api/v1/sources/manual/upload",
        headers=headers,
        data={
            "title": "Rich Hydrology PDF",
            "new_project_title": "Hydrology Study Course",
            "language": "en",
            "transcript_format": "pdf",
        },
        files={"file": ("rich_hydrology.pdf", rich_pdf, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    course_id = up.json()["project_id"]

    fc = client.post(
        "/api/v1/study/flashcards/generate",
        headers=headers,
        json={
            "title": "10 Cards",
            "card_type": "qa",
            "count": 10,
            "difficulty": "mixed",
            "language": "en",
            "course_ids": [course_id],
            "allow_external_transmission": False,
        },
    )
    assert fc.status_code == 201, fc.text
    fc_data = fc.json()
    assert len(fc_data["flashcards"]) == 10
    assert all(card["answer"].strip() != "Fig." for card in fc_data["flashcards"])
    assert all("00:00:" not in card["prompt"] for card in fc_data["flashcards"])
    assert any("p." in card["prompt"] for card in fc_data["flashcards"])

    qz = client.post(
        "/api/v1/study/quizzes/generate",
        headers=headers,
        json={
            "title": "10 Questions",
            "question_types": ["mcq", "true_false", "short_answer"],
            "count": 10,
            "difficulty": "mixed",
            "language": "en",
            "course_ids": [course_id],
            "allow_external_transmission": False,
        },
    )
    assert qz.status_code == 201, qz.text
    qz_data = qz.json()
    assert len(qz_data["quiz_questions"]) == 10
    assert all("00:00:" not in q["question_text"] for q in qz_data["quiz_questions"])
