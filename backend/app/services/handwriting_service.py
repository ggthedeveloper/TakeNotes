"""Business service for Phase 5 Personalized Handwriting & Handwritten Notes Rendering."""

from __future__ import annotations

import base64
import shutil
from pathlib import Path
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, BadRequestError, NotFoundError
from app.db.models.handwriting import (
    HandwritingGlyph,
    HandwritingJob,
    HandwritingProfile,
    HandwritingProfileVersion,
    HandwrittenRender,
)
from app.handwriting.extractor import process_and_extract_samples
from app.handwriting.font_builder import compile_personalized_ttf
from app.handwriting.registry import (
    get_ready_made_font,
    inspect_font_capabilities,
    list_ready_made_fonts,
    render_font_preview_png,
)
from app.handwriting.renderer import HandwritingRenderConfig, HandwrittenDocumentRenderer
from app.handwriting.templates import generate_template_pdf
from app.jobs.runner import JobRunner
from app.notes.schemas import LectureNotesDocument
from app.repositories.handwriting_repository import HandwritingRepository
from app.repositories.notes_repository import NotesRepository
from app.schemas.handwriting import ProfilePreviewResponse


class HandwritingService:
    """Orchestrates custom font creation, ownership, sample isolation, and rendering."""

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
        self.repo = HandwritingRepository(db)
        self.notes_repo = NotesRepository(db)
        self.job_runner = JobRunner(session_factory=session_factory, settings=self.settings)

    def _storage_root(self) -> Path:
        root = Path(self.settings.HANDWRITING_STORAGE_DIR).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _resolve_private_path(self, stored_path: str | None) -> Path:
        if not stored_path:
            raise NotFoundError("Requested handwriting asset does not exist.")
        root = self._storage_root()
        target = Path(stored_path).resolve()
        if not target.is_relative_to(root):
            raise AuthorizationError("Invalid storage path reference.")
        if not target.exists():
            raise NotFoundError("Stored handwriting file was not found on disk.")
        return target

    def get_owned_profile(self, *, profile_id: UUID, user_id: UUID) -> HandwritingProfile:
        profile = self.repo.get_profile(profile_id)
        if profile is None:
            raise NotFoundError("Handwriting profile not found.")
        if profile.user_id != user_id:
            raise AuthorizationError("Access denied for this handwriting profile.")
        return profile

    def get_owned_glyph(self, *, glyph_id: UUID, user_id: UUID) -> HandwritingGlyph:
        glyph = self.repo.get_glyph(glyph_id)
        if glyph is None:
            raise NotFoundError("Handwriting glyph not found.")
        self.get_owned_profile(profile_id=glyph.profile_id, user_id=user_id)
        return glyph

    def get_owned_render(self, *, render_id: UUID, user_id: UUID) -> HandwrittenRender:
        render = self.repo.get_render(render_id)
        if render is None:
            raise NotFoundError("Handwritten render not found.")
        if render.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this rendered document.")
        return render

    def get_owned_job(self, *, job_id: UUID, user_id: UUID) -> HandwritingJob:
        job = self.repo.get_job(job_id)
        if job is None:
            raise NotFoundError("Handwriting job not found.")
        if job.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this job.")
        return job

    def list_ready_made_fonts(self):
        return list_ready_made_fonts()

    def get_ready_made_preview(self, font_id: str) -> bytes:
        font = get_ready_made_font(font_id)
        if font is None:
            raise NotFoundError(f"Handwriting font '{font_id}' was not found.")
        return render_font_preview_png(font_path=font.font_file, title=font.font_name)

    def get_sample_template_pdf(self, language: str) -> bytes:
        if language not in {"en", "hi", "hinglish"}:
            raise BadRequestError("Template language must be 'en', 'hi', or 'hinglish'.")
        return generate_template_pdf(language=language)

    def create_profile(
        self, *, user_id: UUID, profile_name: str, language: str
    ) -> HandwritingProfile:
        return self.repo.create_profile(
            user_id=user_id,
            profile_name=profile_name,
            language=language,
        )

    def list_profiles(self, *, user_id: UUID) -> tuple[list[HandwritingProfile], int]:
        return self.repo.list_profiles(user_id)

    def update_profile(
        self,
        *,
        user_id: UUID,
        profile_id: UUID,
        profile_name: str | None,
        is_approved: bool | None,
    ) -> HandwritingProfile:
        profile = self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        if profile_name is not None:
            profile.profile_name = profile_name.strip()[:160]
        if is_approved is not None:
            if is_approved and not profile.font_file_path:
                raise BadRequestError("Generate a personalized font before approving the profile.")
            profile.is_approved = is_approved
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return profile

    def delete_profile(self, *, user_id: UUID, profile_id: UUID) -> None:
        profile = self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        profile_dir = self._storage_root() / str(user_id) / str(profile.id)
        self.repo.delete_profile(profile)
        if profile_dir.exists() and profile_dir.resolve().is_relative_to(self._storage_root()):
            shutil.rmtree(profile_dir, ignore_errors=True)

    def upload_samples(
        self,
        *,
        user_id: UUID,
        profile_id: UUID,
        uploads: list[tuple[str, bytes]],
    ) -> tuple[HandwritingProfile, list[HandwritingGlyph], float, float, list[str], list[str]]:
        profile = self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        for filename, raw in uploads:
            if len(raw) > self.settings.MAX_HANDWRITING_SAMPLE_BYTES:
                raise BadRequestError(
                    f"File '{filename}' exceeds the maximum allowed upload size of "
                    f"{self.settings.MAX_HANDWRITING_SAMPLE_BYTES // (1024 * 1024)} MB."
                )

        existing = self.repo.list_glyphs(profile.id)
        existing_counts: dict[str, int] = {}
        for g in existing:
            existing_counts[g.character] = max(existing_counts.get(g.character, 0), g.variant_index)

        glyph_dir = self._storage_root() / str(user_id) / str(profile.id) / "glyphs"
        extraction = process_and_extract_samples(
            uploads=uploads,
            language=profile.language,
            glyph_output_dir=glyph_dir,
            existing_counts=existing_counts,
        )

        # Persist extracted glyphs cleanly inside user-isolated storage
        saved_glyphs = self.repo.add_glyphs(
            profile.id,
            [
                {
                    "character": item.character,
                    "variant_index": item.variant_index,
                    "glyph_file_path": str(item.glyph_file_path),
                    "bbox": item.bbox,
                    "confidence": item.confidence,
                    "is_verified": item.confidence >= 0.72,
                }
                for item in extraction.extracted_glyphs
            ],
        )

        all_glyphs = self.repo.list_glyphs(profile.id)
        verified_count = sum(1 for g in all_glyphs if g.is_verified)
        coverage = {
            "expected_count": extraction.expected_count,
            "extracted_count": len(all_glyphs),
            "verified_count": verified_count,
            "coverage_ratio": round(
                len({g.character for g in all_glyphs}) / max(1, extraction.expected_count), 4
            ),
            "missing_characters": extraction.missing_characters,
            "sample_quality_score": extraction.sample_quality_score,
            "sharpness_score": extraction.sharpness_score,
            "warnings": extraction.warnings,
        }
        profile.generation_status = "review_pending"
        profile.glyph_coverage = coverage
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)

        return (
            profile,
            saved_glyphs,
            extraction.sample_quality_score,
            extraction.sharpness_score,
            extraction.missing_characters,
            extraction.warnings,
        )

    def list_glyphs(self, *, user_id: UUID, profile_id: UUID) -> list[HandwritingGlyph]:
        self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        return self.repo.list_glyphs(profile_id)

    def get_glyph_image_bytes(self, *, user_id: UUID, glyph_id: UUID) -> bytes:
        glyph = self.get_owned_glyph(glyph_id=glyph_id, user_id=user_id)
        path = self._resolve_private_path(glyph.glyph_file_path)
        return path.read_bytes()

    def update_glyph_mapping(
        self,
        *,
        user_id: UUID,
        glyph_id: UUID,
        character: str,
        is_verified: bool,
    ) -> HandwritingGlyph:
        glyph = self.get_owned_glyph(glyph_id=glyph_id, user_id=user_id)
        glyph.character = character.strip()
        glyph.is_verified = is_verified
        self.db.add(glyph)
        self.db.commit()
        self.db.refresh(glyph)
        return glyph

    def start_font_generation(
        self,
        *,
        user_id: UUID,
        profile_id: UUID,
        background_tasks: BackgroundTasks,
    ) -> tuple[HandwritingProfile, HandwritingJob]:
        profile = self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        glyphs = self.repo.list_glyphs(profile.id)
        if not glyphs:
            raise BadRequestError("Upload and extract samples before generating a font.")

        profile.generation_status = "generating_font"
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)

        job = self.repo.create_job(
            user_id=user_id,
            profile_id=profile.id,
            job_type="font_generation",
            execution_mode=self.job_runner._execution_mode(),
        )
        session_factory = self.session_factory
        storage_root = self._storage_root()

        def _compile_job() -> None:
            with session_factory() as db:
                repo = HandwritingRepository(db)
                prof = repo.get_profile(profile_id)
                job_row = repo.get_job(job.id)
                if prof is None or job_row is None:
                    return
                try:
                    repo.update_job_state(job_row, status="generating_font", progress=40)
                    prof_glyphs = repo.list_glyphs(prof.id)
                    verified_glyphs = [g for g in prof_glyphs if g.is_verified] or prof_glyphs
                    next_ver = prof.current_version + 1
                    font_out = storage_root / str(user_id) / str(prof.id) / f"font_v{next_ver}.ttf"

                    compiled = compile_personalized_ttf(
                        profile_name=prof.profile_name,
                        language=prof.language,
                        version_number=next_ver,
                        glyph_records=[
                            (g.character, g.variant_index, Path(g.glyph_file_path))
                            for g in verified_glyphs
                        ],
                        output_ttf_path=font_out,
                    )
                    repo.update_job_state(job_row, status="validating_font", progress=80)

                    prev_png_bytes = render_font_preview_png(
                        font_path=compiled.font_path,
                        title=f"{prof.profile_name} v{next_ver}",
                    )
                    prev_path = (
                        storage_root / str(user_id) / str(prof.id) / f"preview_v{next_ver}.png"
                    )
                    prev_path.write_bytes(prev_png_bytes)

                    prev_cov = dict(prof.glyph_coverage or {})
                    prev_cov.update(
                        {
                            "glyph_count": compiled.glyph_count,
                            "verified_count": len(verified_glyphs),
                            "coverage_ratio": compiled.coverage_ratio,
                            "missing_characters": compiled.missing_characters,
                            "supported_characters": compiled.supported_characters,
                            "variant_glyph_map": compiled.variant_glyph_map,
                            "font_validated": compiled.is_valid,
                        }
                    )
                    repo.add_profile_version(
                        prof,
                        font_file_path=str(compiled.font_path),
                        glyph_coverage=prev_cov,
                        preview_image=str(prev_path),
                    )
                    repo.update_job_state(
                        job_row,
                        status="completed",
                        progress=100,
                        result_metadata={
                            "version_number": next_ver,
                            "glyph_count": compiled.glyph_count,
                            "coverage_ratio": compiled.coverage_ratio,
                        },
                        completed=True,
                    )
                except Exception as exc:
                    prof.generation_status = "failed"
                    db.add(prof)
                    db.commit()
                    repo.update_job_state(
                        job_row,
                        status="failed",
                        progress=100,
                        error_code="font_generation_failed",
                        error_message=str(exc),
                        completed=True,
                    )

        background_tasks.add_task(_compile_job)
        return profile, job

    def preview_custom_profile(
        self,
        *,
        user_id: UUID,
        profile_id: UUID,
        sample_text: str | None,
    ) -> ProfilePreviewResponse:
        profile = self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        font_path = self._resolve_private_path(profile.font_file_path)
        _, _, _, cmap_cps = inspect_font_capabilities(str(font_path))

        lines = (
            [ln.strip() for ln in sample_text.splitlines() if ln.strip()][:6]
            if sample_text and sample_text.strip()
            else [
                f"{profile.profile_name} — Live Font Sample",
                "Numbers & Math: 0123456789  E = mc^2  a + b = c",
                "Mixed Terms: Eigenvalue, O(n log n), Gradient Descent",
                "Hindi Sample: विज्ञान और गणित के हस्तलिखित नोट्स",
            ]
        )

        # Check explicit missing glyphs across supplied sample lines
        missing: list[str] = []
        for ln in lines:
            for ch in ln:
                if ch.strip() and ord(ch) not in cmap_cps and ch not in missing:
                    missing.append(ch)

        png_bytes = render_font_preview_png(
            font_path=font_path,
            title=profile.profile_name,
            sample_lines=lines,
        )
        warnings: list[str] = []
        if missing:
            warnings.append(
                f"{len(missing)} character(s) missing from personal font were rendered using "
                f"explicit script fallback: {' '.join(missing[:16])}"
            )

        cov_ratio = float((profile.glyph_coverage or {}).get("coverage_ratio", 0.0))
        return ProfilePreviewResponse(
            preview_base64=base64.b64encode(png_bytes).decode("ascii"),
            missing_characters=missing,
            coverage_ratio=cov_ratio,
            warnings=warnings,
        )

    def get_profile_preview_png(self, *, user_id: UUID, profile_id: UUID) -> bytes:
        profile = self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        path = self._resolve_private_path(profile.preview_image)
        return path.read_bytes()

    def list_profile_versions(
        self, *, user_id: UUID, profile_id: UUID
    ) -> list[HandwritingProfileVersion]:
        self.get_owned_profile(profile_id=profile_id, user_id=user_id)
        return self.repo.list_versions(profile_id)

    def start_document_render(
        self,
        *,
        user_id: UUID,
        document_id: UUID,
        config: HandwritingRenderConfig,
        background_tasks: BackgroundTasks,
    ) -> tuple[HandwrittenRender, HandwritingJob]:
        doc_row = self.notes_repo.get_document(document_id)
        if doc_row is None:
            raise NotFoundError("Notes document not found.")
        if doc_row.user_id != user_id:
            raise AuthorizationError("You do not have permission to render this notes document.")
        if doc_row.status != "completed" or not doc_row.document_content:
            raise BadRequestError("Notes document must complete before handwriting rendering.")

        profile_id: UUID | None = None
        if config.profile_id:
            prof = self.get_owned_profile(profile_id=UUID(config.profile_id), user_id=user_id)
            if not prof.font_file_path:
                raise BadRequestError("Personal handwriting profile has no compiled font yet.")
            profile_id = prof.id
        else:
            if get_ready_made_font(config.font_id) is None:
                raise NotFoundError(f"Ready-made font '{config.font_id}' does not exist.")

        render = self.repo.create_render(
            user_id=user_id,
            document_id=doc_row.id,
            profile_id=profile_id,
            font_id="custom" if profile_id else config.font_id,
            render_config=config.model_dump(mode="json"),
        )
        job = self.repo.create_job(
            user_id=user_id,
            document_id=doc_row.id,
            profile_id=profile_id,
            render_id=render.id,
            job_type="document_render",
            execution_mode=self.job_runner._execution_mode(),
        )

        session_factory = self.session_factory
        storage_root = self._storage_root()

        def _render_job() -> None:
            with session_factory() as db:
                repo = HandwritingRepository(db)
                nrepo = NotesRepository(db)
                r_row = repo.get_render(render.id)
                j_row = repo.get_job(job.id)
                d_row = nrepo.get_document(document_id)
                if r_row is None or j_row is None or d_row is None or not d_row.document_content:
                    return
                try:
                    repo.update_job_state(j_row, status="rendering_handwriting", progress=35)
                    notes_model = LectureNotesDocument.model_validate(d_row.document_content)

                    custom_ttf: Path | None = None
                    variant_map: dict[str, list[str]] | None = None
                    if profile_id is not None:
                        prof = repo.get_profile(profile_id)
                        if prof and prof.font_file_path:
                            custom_ttf = Path(prof.font_file_path)
                            variant_map = (prof.glyph_coverage or {}).get("variant_glyph_map")

                    renderer = HandwrittenDocumentRenderer()
                    result = renderer.render(
                        document=notes_model,
                        config=config,
                        custom_font_path=custom_ttf,
                        variant_glyph_map=variant_map,
                    )

                    render_dir = storage_root / str(user_id) / "renders" / str(r_row.id)
                    render_dir.mkdir(parents=True, exist_ok=True)
                    page_paths: list[str] = []
                    svg_paths: list[str] = []
                    for idx, (png_b, svg_s) in enumerate(
                        zip(result.pages_png, result.svg_pages, strict=True), start=1
                    ):
                        p_file = render_dir / f"page_{idx}.png"
                        p_file.write_bytes(png_b)
                        page_paths.append(str(p_file))
                        s_file = render_dir / f"page_{idx}.svg"
                        s_file.write_text(svg_s, encoding="utf-8")
                        svg_paths.append(str(s_file))

                    pdf_file = render_dir / "handwritten_notes.pdf"
                    pdf_file.write_bytes(result.pdf_bytes)

                    r_row.status = "completed"
                    r_row.page_count = result.page_count
                    r_row.page_files = page_paths
                    r_row.svg_files = svg_paths
                    r_row.pdf_file = str(pdf_file)
                    r_row.fallback_report = result.fallback_report
                    db.add(r_row)
                    db.commit()
                    db.refresh(r_row)

                    repo.update_job_state(
                        j_row,
                        status="completed",
                        progress=100,
                        result_metadata={
                            "render_id": str(r_row.id),
                            "page_count": result.page_count,
                        },
                        completed=True,
                    )
                except Exception as exc:
                    r_row.status = "failed"
                    db.add(r_row)
                    db.commit()
                    repo.update_job_state(
                        j_row,
                        status="failed",
                        progress=100,
                        error_code="handwriting_render_failed",
                        error_message=str(exc),
                        completed=True,
                    )

        background_tasks.add_task(_render_job)
        return render, job

    def list_renders_for_document(
        self, *, user_id: UUID, document_id: UUID
    ) -> list[HandwrittenRender]:
        doc_row = self.notes_repo.get_document(document_id)
        if doc_row is None:
            raise NotFoundError("Notes document not found.")
        if doc_row.user_id != user_id:
            raise AuthorizationError("You do not have permission to access this document.")
        return self.repo.list_renders_for_document(document_id, user_id)

    def get_render_page_png(self, *, user_id: UUID, render_id: UUID, page_number: int) -> bytes:
        render = self.get_owned_render(render_id=render_id, user_id=user_id)
        if page_number < 1 or page_number > len(render.page_files):
            raise NotFoundError("Rendered page number not found.")
        path = self._resolve_private_path(render.page_files[page_number - 1])
        return path.read_bytes()

    def get_render_pdf(self, *, user_id: UUID, render_id: UUID) -> bytes:
        render = self.get_owned_render(render_id=render_id, user_id=user_id)
        path = self._resolve_private_path(render.pdf_file)
        return path.read_bytes()
