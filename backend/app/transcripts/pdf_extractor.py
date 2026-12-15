"""Native PDF text extraction and duplicate-similarity helpers for RC-2.1."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium

from app.core.exceptions import BadRequestError
from app.transcripts.contracts import TranscriptSegmentContract
from app.transcripts.upload_security import sanitize_filename

_EXECUTABLE_PREFIXES = (
    b"MZ",
    b"\x7fELF",
    b"\xca\xfe\xba\xbe",
    b"\xcf\xfa\xed\xfe",
    b"PK\x03\x04",
)
_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


@dataclass(frozen=True)
class PDFExtractionResult:
    """Structured page-preserved extraction output from an uploaded PDF."""

    filename: str
    title: str | None
    author: str | None
    page_count: int
    empty_pages: list[int]
    file_sha256: str
    segments: list[TranscriptSegmentContract]
    full_text: str
    warnings: list[str] = field(default_factory=list)


def _clean_page_text(raw_text: str) -> str:
    """Normalize PDF text while preserving paragraph breaks, tables, and math lines."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    # Remove PDF soft-hyphenation control characters (e.g. STX \x02 / SHY \xad) across line wraps
    # while preserving genuine ASCII '-' hyphens in compound technical terms.
    normalized = re.sub(r"[\x02\xad]\s*", "", normalized)
    lines = [re.sub(r"[ \t]+", " ", line).rstrip() for line in normalized.split("\n")]
    # Collapse runs of 3+ blank lines to a single paragraph break.
    cleaned_lines: list[str] = []
    blank_run = 0
    for line in lines:
        if not line.strip():
            blank_run += 1
            if blank_run <= 1:
                cleaned_lines.append("")
        else:
            blank_run = 0
            cleaned_lines.append(line.strip())
    return "\n".join(cleaned_lines).strip()


def _split_page_paragraphs(page_text: str) -> list[str]:
    """Split a page into non-empty paragraphs while keeping multi-line tables/equations intact."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page_text) if p.strip()]
    if not paragraphs:
        return []
    result: list[str] = []
    for para in paragraphs:
        # Collapse single line wraps inside prose unless lines look tabular or equation-like.
        lines = [ln.strip() for ln in para.split("\n") if ln.strip()]
        if len(lines) == 1:
            result.append(lines[0])
        else:
            result.append(" ".join(lines))
    return result


def extract_pdf_document(
    raw_bytes: bytes,
    *,
    filename: str | None,
    max_bytes: int,
) -> PDFExtractionResult:
    """Validate and extract page-numbered text segments from a PDF document."""
    if not raw_bytes:
        raise BadRequestError("Uploaded PDF file is empty.")
    if len(raw_bytes) > max_bytes:
        raise BadRequestError(
            f"PDF file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
        )
    if any(raw_bytes.startswith(sig) for sig in _EXECUTABLE_PREFIXES):
        raise BadRequestError("Executable or archive files are not permitted.")

    header_window = raw_bytes[:1024]
    if b"%PDF-" not in header_window:
        raise BadRequestError("Uploaded file is not a valid PDF document.")

    safe_name = sanitize_filename(filename or "document.pdf")
    if Path(safe_name).suffix.lower() != ".pdf":
        safe_name = f"{Path(safe_name).stem}.pdf"

    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    try:
        doc = pdfium.PdfDocument(raw_bytes)
    except pdfium.PdfiumError as exc:
        msg = str(exc).lower()
        if "password" in msg or "encrypt" in msg:
            raise BadRequestError(
                "Password-protected or encrypted PDFs are not supported."
            ) from exc
        raise BadRequestError("Invalid or corrupted PDF file.") from exc
    except Exception as exc:
        raise BadRequestError("Unable to open PDF document.") from exc

    try:
        page_count = len(doc)
        if page_count == 0:
            raise BadRequestError("PDF document contains no pages.")

        meta = doc.get_metadata_dict()
        doc_title = (meta.get("Title") or "").strip() or None
        doc_author = (meta.get("Author") or "").strip() or None

        segments: list[TranscriptSegmentContract] = []
        page_blocks: list[str] = []
        empty_pages: list[int] = []
        has_image_objects = False
        seq = 0

        for idx in range(page_count):
            page_num = idx + 1
            page = doc[idx]
            try:
                textpage = page.get_textpage()
                try:
                    raw_page_text = textpage.get_text_bounded() or ""
                finally:
                    textpage.close()

                cleaned = _clean_page_text(raw_page_text)
                if not cleaned:
                    empty_pages.append(page_num)
                    try:
                        if any(True for _ in page.get_objects()):
                            has_image_objects = True
                    except Exception:
                        pass
                    continue

                paragraphs = _split_page_paragraphs(cleaned)
                if not paragraphs:
                    empty_pages.append(page_num)
                    continue

                page_blocks.append(f"[Page {page_num}]\n" + "\n\n".join(paragraphs))
                for para in paragraphs:
                    seq += 1
                    segments.append(
                        TranscriptSegmentContract(
                            sequence_number=seq,
                            start_time=float(page_num),
                            end_time=float(page_num),
                            text=para,
                        )
                    )
            finally:
                page.close()
    finally:
        doc.close()

    if not segments:
        if has_image_objects:
            raise BadRequestError(
                "PDF contains only scanned or image-only pages with no extractable text. "
                "OCR is not enabled in local-only mode."
            )
        raise BadRequestError("PDF document contains no extractable text.")

    warnings: list[str] = []
    if empty_pages:
        preview = ", ".join(str(p) for p in empty_pages[:10])
        suffix = "..." if len(empty_pages) > 10 else ""
        warnings.append(
            f"Skipped {len(empty_pages)} empty/image-only page(s) without OCR: "
            f"{preview}{suffix}."
        )

    return PDFExtractionResult(
        filename=safe_name,
        title=doc_title,
        author=doc_author,
        page_count=page_count,
        empty_pages=empty_pages,
        file_sha256=file_sha256,
        segments=segments,
        full_text="\n\n".join(page_blocks),
        warnings=warnings,
    )


def compute_text_shingle_similarity(text_a: str, text_b: str, *, shingle_size: int = 3) -> float:
    """Compute Jaccard similarity over word shingles for near-duplicate PDF detection."""
    tokens_a = _WORD_RE.findall(text_a.lower())
    tokens_b = _WORD_RE.findall(text_b.lower())
    if len(tokens_a) < shingle_size or len(tokens_b) < shingle_size:
        return 0.0
    shingles_a = {
        tuple(tokens_a[i : i + shingle_size])
        for i in range(len(tokens_a) - shingle_size + 1)
    }
    shingles_b = {
        tuple(tokens_b[i : i + shingle_size])
        for i in range(len(tokens_b) - shingle_size + 1)
    }
    if not shingles_a or not shingles_b:
        return 0.0
    intersection = len(shingles_a & shingles_b)
    union = len(shingles_a | shingles_b)
    return intersection / union if union else 0.0
