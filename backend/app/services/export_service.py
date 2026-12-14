"""Business service for Phase 6 Document Studio, Multi-Format Exports, Storage & Cleanup."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pypdfium2 as pdfium
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, BadRequestError, NotFoundError
from app.db.models.export import DocumentExport
from app.exports.html_exporter import export_standalone_html
from app.exports.pdf_renderer import (
    render_handwritten_export,
    render_playlist_separate_lectures_zip,
    render_professional_pdf,
)
from app.exports.schemas import ExportConfiguration, filter_notes_document_sections
from app.exports.text_converters import (
    convert_notes_to_markdown,
    convert_notes_to_txt,
    export_svg_package,
)
from app.handwriting.renderer import HandwritingRenderConfig, HandwrittenDocumentRenderer
from app.jobs.runner import JobRunner
from app.notes.schemas import LectureNotesDocument
from app.repositories.export_repository import ExportRepository
from app.repositories.handwriting_repository import HandwritingRepository
from app.repositories.notes_repository import NotesRepository
from app.schemas.export import ExportPreviewResponse


class ExportService:
    """Orchestrates validated document exports, private storage, expiration, and previews."""

    def __init__(
        self,
        db: Session,
        *,
        session_factory: sessionmaker[Session],
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.session_factory = session_factory
        self.settings = settings or get_settings()
        self.repo = ExportRepository(db)
        self.notes_repo = NotesRepository(db)
        self.hw_repo = HandwritingRepository(db)
        self.job_runner = JobRunner(session_factory=session_factory, settings=self.settings)

    def _storage_root(self) -> Path:
        root = Path(self.settings.EXPORTS_STORAGE_DIR).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _resolve_private_path(self, stored_path: str | None) -> Path:
        if not stored_path:
            raise NotFoundError("Export file is not available.")
        root = self._storage_root()
        target = Path(stored_path).resolve()
        if not target.is_relative_to(root):
            raise AuthorizationError("Invalid export storage path.")
        if not target.exists():
            raise NotFoundError("Export file no longer exists on disk.")
        return target

    def _validate_owned_document_and_profile(
        self,
        *,
        user_id: UUID,
        config: ExportConfiguration,
    ) -> tuple[LectureNotesDocument, Path | None, dict[str, list[str]] | None]:
        doc_row = self.notes_repo.get_document(config.document_id)
        if doc_row is None:
            raise NotFoundError("Notes document not found.")
        if doc_row.user_id != user_id:
            raise AuthorizationError("You do not have permission to export this notes document.")
        if doc_row.status != "completed" or not doc_row.document_content:
            raise BadRequestError("Notes document must complete generation before exporting.")

        custom_ttf: Path | None = None
        variant_map: dict[str, list[str]] | None = None
        if config.handwriting_profile_id:
            prof = self.hw_repo.get_profile(UUID(config.handwriting_profile_id))
            if prof is None:
                raise NotFoundError("Handwriting profile not found.")
            if prof.user_id != user_id:
                raise AuthorizationError(
                    "You do not have permission to use this handwriting profile."
                )
            if not prof.font_file_path:
                raise BadRequestError("Selected handwriting profile has no compiled font yet.")
            custom_ttf = Path(prof.font_file_path)
            variant_map = (prof.glyph_coverage or {}).get("variant_glyph_map")

        notes_model = LectureNotesDocument.model_validate(doc_row.document_content)
        return notes_model, custom_ttf, variant_map

    def get_owned_export(self, *, export_id: UUID, user_id: UUID) -> DocumentExport:
        row = self.repo.get_export(export_id)
        if row is None:
            raise NotFoundError("Document export not found.")
        if row.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this export.")
        return row

    def list_exports(
        self,
        *,
        user_id: UUID,
        document_id: UUID | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> tuple[list[DocumentExport], int]:
        return self.repo.list_for_user(
            user_id,
            document_id=document_id,
            limit=limit,
            offset=offset,
        )

    def start_export(
        self,
        *,
        user_id: UUID,
        config: ExportConfiguration,
        background_tasks,
    ) -> DocumentExport:
        self._validate_owned_document_and_profile(user_id=user_id, config=config)

        canon = json.dumps(config.model_dump(mode="json"), sort_keys=True)
        dedup_key = hashlib.sha256(f"{user_id}:{canon}".encode()).hexdigest()[:48]

        row = self.repo.create_export(
            user_id=user_id,
            document_id=config.document_id,
            export_format=config.format,
            configuration=config.model_dump(mode="json"),
            dedup_key=dedup_key,
            execution_mode=self.job_runner._execution_mode(),
        )

        session_factory = self.session_factory
        storage_root = self._storage_root()
        exp_hours = self.settings.EXPORT_EXPIRATION_HOURS
        export_id = row.id

        def _run_export() -> None:
            with session_factory() as db:
                repo = ExportRepository(db)
                notes_repo = NotesRepository(db)
                hw_repo = HandwritingRepository(db)
                exp = repo.get_export(export_id)
                if exp is None:
                    return
                try:
                    exp.status = "rendering_export"
                    exp.progress = 30
                    db.add(exp)
                    db.commit()

                    doc_row = notes_repo.get_document(config.document_id)
                    if doc_row is None or not doc_row.document_content:
                        raise NotFoundError("Notes document unavailable for export.")
                    notes_model = LectureNotesDocument.model_validate(doc_row.document_content)

                    custom_ttf: Path | None = None
                    variant_map: dict[str, list[str]] | None = None
                    if config.handwriting_profile_id:
                        prof = hw_repo.get_profile(UUID(config.handwriting_profile_id))
                        if prof and prof.font_file_path:
                            custom_ttf = Path(prof.font_file_path)
                            variant_map = (prof.glyph_coverage or {}).get("variant_glyph_map")

                    raw_bytes, file_name, mime_type, page_count, val_report = _execute_render(
                        notes_model=notes_model,
                        config=config,
                        custom_ttf=custom_ttf,
                        variant_map=variant_map,
                    )

                    exp.status = "packaging_export"
                    exp.progress = 85
                    db.add(exp)
                    db.commit()

                    user_dir = storage_root / str(user_id)
                    user_dir.mkdir(parents=True, exist_ok=True)
                    safe_ext = Path(file_name).suffix or ".bin"
                    disk_path = user_dir / f"exp_{uuid.uuid4().hex}{safe_ext}"
                    disk_path.write_bytes(raw_bytes)

                    now = datetime.now(UTC)
                    exp.status = "completed"
                    exp.progress = 100
                    exp.storage_path = str(disk_path)
                    exp.file_name = file_name[:260]
                    exp.mime_type = mime_type[:120]
                    exp.file_size = len(raw_bytes)
                    exp.checksum = hashlib.sha256(raw_bytes).hexdigest()
                    exp.page_count = page_count
                    exp.validation_report = val_report
                    exp.completed_at = now
                    exp.expires_at = now + timedelta(hours=exp_hours)
                    db.add(exp)
                    db.commit()
                except Exception as exc:
                    exp.status = "failed"
                    exp.progress = 100
                    exp.error_message = str(exc)
                    exp.completed_at = datetime.now(UTC)
                    db.add(exp)
                    db.commit()

        background_tasks.add_task(_run_export)
        return row

    def download_export(self, *, export_id: UUID, user_id: UUID) -> tuple[bytes, str, str]:
        row = self.get_owned_export(export_id=export_id, user_id=user_id)
        if row.status != "completed":
            raise BadRequestError(f"Export is not ready for download (status={row.status}).")
        if row.expires_at:
            exp_dt = (
                row.expires_at.replace(tzinfo=UTC)
                if row.expires_at.tzinfo is None
                else row.expires_at
            )
            if exp_dt <= datetime.now(UTC):
                row.status = "expired"
                self.db.add(row)
                self.db.commit()
                raise BadRequestError("Export download link has expired. Please re-export.")
        path = self._resolve_private_path(row.storage_path)
        return (
            path.read_bytes(),
            row.file_name or "lecture_notes_export",
            row.mime_type or "application/octet-stream",
        )

    def delete_export(self, *, export_id: UUID, user_id: UUID) -> None:
        row = self.get_owned_export(export_id=export_id, user_id=user_id)
        stored = row.storage_path
        self.repo.delete_export(row)
        if stored:
            root = self._storage_root()
            target = Path(stored).resolve()
            if target.is_relative_to(root) and target.exists():
                target.unlink(missing_ok=True)

    def cleanup_expired_exports(self, *, user_id: UUID | None = None) -> int:
        expired = self.repo.list_expired(user_id=user_id)
        root = self._storage_root()
        cleaned = 0
        for row in expired:
            if row.storage_path:
                target = Path(row.storage_path).resolve()
                if target.is_relative_to(root) and target.exists():
                    target.unlink(missing_ok=True)
            row.status = "expired"
            row.storage_path = None
            self.db.add(row)
            cleaned += 1
        if cleaned:
            self.db.commit()
        return cleaned

    def generate_preview(
        self,
        *,
        user_id: UUID,
        config: ExportConfiguration,
    ) -> ExportPreviewResponse:
        notes_model, custom_ttf, variant_map = self._validate_owned_document_and_profile(
            user_id=user_id, config=config
        )
        filtered = filter_notes_document_sections(notes_model, config)

        if config.format == "txt":
            txt = convert_notes_to_txt(filtered, config)
            return ExportPreviewResponse(
                format="txt",
                mime_type="text/plain",
                content_text=txt[:6000],
            )
        if config.format == "markdown":
            md = convert_notes_to_markdown(filtered, config)
            return ExportPreviewResponse(
                format="markdown",
                mime_type="text/markdown",
                content_text=md[:6000],
            )
        if config.format == "html":
            html_doc = export_standalone_html(filtered, config)
            return ExportPreviewResponse(
                format="html",
                mime_type="text/html",
                content_text=html_doc,
            )
        if config.format == "svg":
            svg_bytes, _fn, mime, count = export_svg_package(filtered, config)
            if mime == "image/svg+xml":
                return ExportPreviewResponse(
                    format="svg",
                    mime_type=mime,
                    content_text=svg_bytes.decode("utf-8"),
                    page_count=count,
                )
            return ExportPreviewResponse(
                format="svg",
                mime_type=mime,
                content_text=f"Multi-diagram SVG bundle ({count} scalable illustrations).",
                page_count=count,
            )
        if config.format in {"handwritten_pdf", "png"}:
            hw_cfg = HandwritingRenderConfig(
                font_id="custom" if custom_ttf else config.ready_made_font_id,
                profile_id=config.handwriting_profile_id,
                page_style=config.notebook_style,
                page_size=config.page_size,
                orientation=config.orientation,
                custom_width_mm=config.custom_width_mm,
                custom_height_mm=config.custom_height_mm,
                pen_color=config.pen_color,
                custom_pen_hex=config.custom_pen_hex,
                font_size=config.handwriting_font_size,
                line_spacing=config.line_spacing,
                natural_variation_enabled=config.natural_variation_enabled,
                include_toc=config.include_toc,
                include_formula_sheet=config.include_formula_sheet,
                include_glossary=config.include_glossary,
                include_source_references=config.include_source_references,
                section_numbering=config.section_numbering,
                dpi=min(config.dpi, 150),
            )
            rendered = HandwrittenDocumentRenderer().render(
                document=filtered,
                config=hw_cfg,
                custom_font_path=custom_ttf,
                variant_glyph_map=variant_map,
            )
            return ExportPreviewResponse(
                format=config.format,
                mime_type="image/png",
                preview_base64=base64.b64encode(rendered.pages_png[0]).decode("ascii"),
                page_count=rendered.page_count,
            )

        # Standard Professional PDF preview -> render page 1 to PNG via pypdfium2
        pdf_bytes, val = render_professional_pdf(doc=filtered, config=config)
        pdf_doc = pdfium.PdfDocument(pdf_bytes)
        pil_page = pdf_doc[0].render(scale=1.4).to_pil().convert("RGB")
        buf = io.BytesIO()
        pil_page.save(buf, format="PNG")
        return ExportPreviewResponse(
            format="pdf",
            mime_type="image/png",
            preview_base64=base64.b64encode(buf.getvalue()).decode("ascii"),
            page_count=int(val.get("page_count", 1)),
        )


def _execute_render(
    *,
    notes_model: LectureNotesDocument,
    config: ExportConfiguration,
    custom_ttf: Path | None,
    variant_map: dict[str, list[str]] | None,
) -> tuple[bytes, str, str, int, dict[str, object]]:
    """Run the synchronous format converter/renderer and return bytes + validation metadata."""
    filtered = filter_notes_document_sections(notes_model, config)
    slug = "".join(c if c.isalnum() else "_" for c in filtered.title)[:42].strip("_") or "notes"

    if config.format == "txt":
        txt = convert_notes_to_txt(filtered, config)
        raw = txt.encode("utf-8")
        return (
            raw,
            f"{slug}.txt",
            "text/plain; charset=utf-8",
            1,
            {"valid": True, "chars": len(txt)},
        )

    if config.format == "markdown":
        md = convert_notes_to_markdown(filtered, config)
        raw = md.encode("utf-8")
        return (
            raw,
            f"{slug}.md",
            "text/markdown; charset=utf-8",
            1,
            {"valid": True, "chars": len(md)},
        )

    if config.format == "html":
        html_str = export_standalone_html(filtered, config)
        raw = html_str.encode("utf-8")
        return (
            raw,
            f"{slug}.html",
            "text/html; charset=utf-8",
            1,
            {"valid": True, "sanitized": True},
        )

    if config.format == "svg":
        raw, fname, mime, count = export_svg_package(filtered, config)
        return raw, fname, mime, count, {"valid": True, "diagram_count": count}

    if config.format in {"handwritten_pdf", "png"}:
        return render_handwritten_export(
            doc=filtered,
            config=config,
            custom_font_path=custom_ttf,
            variant_glyph_map=variant_map,
        )

    if config.playlist_separate_lectures and filtered.scope == "playlist":
        zip_bytes, val = render_playlist_separate_lectures_zip(doc=filtered, config=config)
        return (
            zip_bytes,
            f"{slug}_playlist_pdfs.zip",
            "application/zip",
            len(val.get("lectures", [])),
            val,
        )

    pdf_bytes, val = render_professional_pdf(doc=filtered, config=config)
    return (
        pdf_bytes,
        f"{slug}.pdf",
        "application/pdf",
        int(val.get("page_count", 1)),
        val,
    )
