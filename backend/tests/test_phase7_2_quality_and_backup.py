"""Phase 7.2 Quality, Multilingual PDF/HTML/SVG Integrity & SQLite WAL Backup/Recovery Tests."""

from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from tests.test_phase7_e2e_workflows import _build_persistent_test_app

from app.core.config import Settings
from app.db.models.export import DocumentExport
from app.db.models.lecture import Lecture
from app.db.models.notes import NotesDocument
from app.db.models.project import Project
from app.db.models.source import Source
from app.db.sqlite_backup import (
    backup_sqlite_database,
    restore_sqlite_database,
    verify_sqlite_integrity,
)
from app.exports.html_exporter import export_standalone_html
from app.exports.pdf_renderer import render_professional_pdf
from app.exports.schemas import ExportConfiguration
from app.exports.text_converters import build_diagram_svg, export_svg_package
from app.notes.schemas import (
    ContentBlock,
    DiagramSpec,
    LectureNotesDocument,
    NotesSection,
)


def test_phase7_2_sqlite_wal_online_backup_restore_and_fk_integrity(tmp_path: Path) -> None:
    src_db = tmp_path / "qa_wal_source.db"
    backup_db = tmp_path / "qa_backup.db"
    restored_db = tmp_path / "qa_restored.db"
    storage_root = tmp_path / "qa_storage"

    # Populate source DB through live FastAPI app (with WAL active and open pooled connections)
    client, sf1, _settings = _build_persistent_test_app(
        db_file=src_db, storage_root=storage_root
    )
    with client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Backup Tester",
                "email": "backup_qa@example.com",
                "password": "StrongPassword123!",
            },
        )
        assert reg.status_code == 201
        hdrs = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        proj = client.post(
            "/api/v1/projects",
            headers=hdrs,
            json={"title": "WAL Persistence Course", "description": "Backup verification"},
        )
        assert proj.status_code == 201
        project_id = proj.json()["id"]

        src = client.post(
            "/api/v1/sources",
            headers=hdrs,
            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "project_id": project_id},
        )
        assert src.status_code == 201
        lecture_id = src.json()["lectures"][0]["id"]

        srt = b"1\n00:00:01,000 --> 00:00:12,000\nWAL transaction durability check.\n"
        assert (
            client.post(
                f"/api/v1/lectures/{lecture_id}/transcript/upload",
                headers=hdrs,
                files={"file": ("wal.srt", srt, "application/x-subrip")},
            ).status_code
            == 201
        )
        assert (
            client.post(
                f"/api/v1/lectures/{lecture_id}/analyze",
                headers=hdrs,
                json={"language": "en"},
            ).status_code
            == 202
        )
        n_res = client.post(
            f"/api/v1/lectures/{lecture_id}/notes",
            headers=hdrs,
            json={"generation_mode": "detailed", "language": "en"},
        )
        assert n_res.status_code == 202
        doc_id = n_res.json()["document"]["id"]
        doc_content = client.get(f"/api/v1/notes/{doc_id}", headers=hdrs).json()[
            "document_content"
        ]
        doc_content["overview"] = "Committed WAL Edit v2"
        assert (
            client.patch(
                f"/api/v1/notes/{doc_id}",
                headers=hdrs,
                json={
                    "expected_version": 1,
                    "document_content": doc_content,
                    "change_summary": "v2 WAL",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/exports",
                headers=hdrs,
                json={"document_id": doc_id, "format": "markdown"},
            ).status_code
            == 202
        )

        # Perform online backup WHILE source DB connection/WAL is active
        wal_sidecar = tmp_path / "qa_wal_source.db-wal"
        assert wal_sidecar.exists()
        backup_report = backup_sqlite_database(src_db, backup_db)
        assert backup_report["ok"] is True

    # Restore backup into fresh target file & validate integrity + exact row counts + FastAPI access
    restore_report = restore_sqlite_database(backup_db, restored_db)
    assert restore_report["ok"] is True
    assert restore_report["foreign_key_violations"] == 0

    src_counts = {}
    dst_counts = {}
    tables = [
        "users",
        "projects",
        "sources",
        "lectures",
        "transcripts",
        "lecture_analyses",
        "notes_documents",
        "notes_document_versions",
        "document_exports",
    ]
    e_src = create_engine(f"sqlite:///{src_db}")
    e_dst = create_engine(f"sqlite:///{restored_db}")
    with sessionmaker(bind=e_src)() as s1, sessionmaker(bind=e_dst)() as s2:
        for tbl in tables:
            src_counts[tbl] = s1.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar_one()
            dst_counts[tbl] = s2.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar_one()
        assert src_counts == dst_counts
        assert dst_counts["projects"] == 1
        assert dst_counts["notes_document_versions"] >= 2
        assert dst_counts["document_exports"] == 1
        _ = (Project, Source, Lecture, NotesDocument, DocumentExport, Settings, sf1)
    assert verify_sqlite_integrity(restored_db)["ok"] is True

    client_restored, _, _ = _build_persistent_test_app(
        db_file=restored_db, storage_root=storage_root
    )
    with client_restored:
        login = client_restored.post(
            "/api/v1/auth/login",
            json={"email": "backup_qa@example.com", "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        r_hdrs = {"Authorization": f"Bearer {login.json()['access_token']}"}
        restored_note = client_restored.get(f"/api/v1/notes/{doc_id}", headers=r_hdrs)
        assert restored_note.status_code == 200
        assert restored_note.json()["version"] == 2
        assert restored_note.json()["document_content"]["overview"] == "Committed WAL Edit v2"


def test_phase7_2_malicious_html_svg_xss_and_devanagari_pdf_shaping() -> None:
    diagram = DiagramSpec(
        diagram_id="d-sec",
        title='<script>alert("svg_title")</script>Pipeline',
        diagram_type="flowchart",
        mermaid_code=(
            'flowchart TD\nA["<img onerror=alert(1)>Start"] --> B["<svg onload=alert(2)>End"]'
        ),
        caption="Malicious label neutralization test",
    )
    svg_text = build_diagram_svg(diagram)
    parsed = ET.fromstring(svg_text)
    assert parsed.tag == "{http://www.w3.org/2000/svg}svg"
    allowed_tags = {
        "{http://www.w3.org/2000/svg}svg",
        "{http://www.w3.org/2000/svg}defs",
        "{http://www.w3.org/2000/svg}marker",
        "{http://www.w3.org/2000/svg}path",
        "{http://www.w3.org/2000/svg}rect",
        "{http://www.w3.org/2000/svg}line",
        "{http://www.w3.org/2000/svg}text",
    }
    for elem in parsed.iter():
        assert elem.tag in allowed_tags
        for attr in elem.attrib:
            assert not attr.lower().startswith("on")
    assert "<script>" not in svg_text.lower()
    assert "<img" not in svg_text.lower()
    assert "<line " in svg_text

    doc = LectureNotesDocument(
        title="हिंदी एवं हिंग्लिश XSS Audit",
        subtitle="संयुक्ताक्षर: क्ष त्र ज्ञ श्र",
        language="hinglish",
        sections=[
            NotesSection(
                section_id="sec-1",
                title="संयुक्ताक्षर एवं मात्राएँ",
                sequence_number=1,
                blocks=[
                    ContentBlock(
                        block_id="b1",
                        block_type="paragraph",
                        title='<script>window.__xss=1</script>',
                        text="हिंदी पाठ: कि की कु कू कृ। Hinglish concept.",
                    ),
                    ContentBlock(
                        block_id="b2",
                        block_type="diagram_spec",
                        title="Security Diagram",
                        diagram=diagram,
                    ),
                ],
            )
        ],
    )
    cfg = ExportConfiguration(document_id=uuid.uuid4(), format="html", language="hinglish")
    html_out = export_standalone_html(doc, cfg)
    assert "<script>window.__xss=1</script>" not in html_out
    assert "window.__xss" in html_out  # escaped visibly inside text
    assert "&lt;script&gt;" in html_out

    svg_pkg, _, _, count = export_svg_package(doc, cfg)
    assert count == 1
    ET.fromstring(svg_pkg.decode("utf-8"))

    prof_pdf, val = render_professional_pdf(
        doc=doc, config=ExportConfiguration(document_id=uuid.uuid4(), format="pdf")
    )
    assert val["valid"] is True
    assert len(prof_pdf) > 2000
