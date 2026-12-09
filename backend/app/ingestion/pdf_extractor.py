from dataclasses import dataclass
import re

import pymupdf

from app.core.exceptions import BadRequestError, PayloadTooLargeError

_GENERIC_TITLES = {
    "untitled",
    "document",
    "microsoft word",
    "powerpoint presentation",
}


@dataclass(slots=True)
class ExtractedPage:
    """Single extracted PDF page preserving 1-based page numbering."""

    page_number: int
    text: str


@dataclass(slots=True)
class ExtractedPDF:
    """Structured extraction output from PyMuPDF."""

    page_count: int
    pages: list[ExtractedPage]
    title: str | None
    authors: list[str] | None


def _clean_metadata_value(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = re.sub(r"\s+", " ", value).strip()
    if not cleaned:
        return None
    if cleaned.lower() in _GENERIC_TITLES:
        return None
    return cleaned


def _parse_authors(raw_author: object) -> list[str] | None:
    cleaned = _clean_metadata_value(raw_author)
    if not cleaned:
        return None

    parts = [
        part.strip()
        for part in re.split(r"[;|]|\band\b", cleaned)
        if part.strip()
    ]
    if len(parts) == 1 and "," in parts[0]:
        comma_parts = [p.strip() for p in parts[0].split(",") if p.strip()]
        if len(comma_parts) > 1:
            parts = comma_parts

    return parts or None


def _clean_page_text(raw_text: str) -> str:
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n")]
    collapsed: list[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1 and collapsed:
                collapsed.append("")
        else:
            blank_run = 0
            collapsed.append(line)
    return "\n".join(collapsed).strip()


def validate_pdf_bytes(data: bytes, filename: str | None, max_bytes: int) -> None:
    """Validate extension, size, PDF header, encryption, and readability."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise BadRequestError("Only PDF files (.pdf) are supported.")

    if not data:
        raise BadRequestError("Uploaded PDF file is empty.")

    if len(data) > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024), 2)
        raise PayloadTooLargeError(
            f"Uploaded PDF exceeds the maximum allowed size of {max_mb} MB."
        )

    if b"%PDF-" not in data[:1024]:
        raise BadRequestError("Uploaded file does not have a valid PDF signature.")

    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise BadRequestError(
                    "Password-protected or encrypted PDFs are not supported."
                )
            if doc.page_count < 1:
                raise BadRequestError("Uploaded PDF contains no pages.")
    except BadRequestError:
        raise
    except Exception as exc:
        raise BadRequestError(
            "Unable to parse PDF file; the document may be corrupted."
        ) from exc


def extract_pdf_content(data: bytes) -> ExtractedPDF:
    """Extract page-indexed text and genuine PDF metadata using PyMuPDF."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("Password-protected or encrypted PDFs are not supported.")

        metadata = doc.metadata or {}
        title = _clean_metadata_value(metadata.get("title"))
        authors = _parse_authors(metadata.get("author"))

        pages: list[ExtractedPage] = []
        for idx in range(doc.page_count):
            raw_text = doc.load_page(idx).get_text("text")
            cleaned_text = _clean_page_text(raw_text)
            if cleaned_text:
                pages.append(ExtractedPage(page_number=idx + 1, text=cleaned_text))

        if not pages:
            raise ValueError(
                "No extractable text found in PDF (scanned or image-only PDFs are not supported)."
            )

        return ExtractedPDF(
            page_count=doc.page_count,
            pages=pages,
            title=title,
            authors=authors,
        )
