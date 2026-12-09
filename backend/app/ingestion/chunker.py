from dataclasses import dataclass
import uuid

from app.ingestion.pdf_extractor import ExtractedPage

_SEPARATORS = ("\n\n", "\n", ". ", " ")


@dataclass(slots=True)
class TextChunk:
    """Chunk produced from a PDF page preserving stable ID and provenance."""

    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    page_number: int
    chunk_index: int
    content: str
    token_count: int


def make_chunk_id(paper_id: uuid.UUID, chunk_index: int) -> uuid.UUID:
    """Generate a stable deterministic UUID linking PostgreSQL chunks and Qdrant points."""
    return uuid.uuid5(paper_id, f"chunk:{chunk_index}")


def _split_recursive(text: str, max_chars: int, sep_index: int = 0) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    if sep_index >= len(_SEPARATORS):
        return [
            cleaned[i : i + max_chars].strip()
            for i in range(0, len(cleaned), max_chars)
            if cleaned[i : i + max_chars].strip()
        ]

    sep = _SEPARATORS[sep_index]
    parts = cleaned.split(sep)
    if len(parts) == 1:
        return _split_recursive(cleaned, max_chars, sep_index + 1)

    segments: list[str] = []
    current = ""
    for idx, part in enumerate(parts):
        piece = part if idx == len(parts) - 1 or sep == " " else f"{part}{sep.rstrip()}"
        piece = piece.strip()
        if not piece:
            continue

        joiner = " " if sep in (" ", ". ") else "\n"
        candidate = f"{current}{joiner}{piece}".strip() if current else piece

        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                segments.append(current)
                current = ""
            if len(piece) <= max_chars:
                current = piece
            else:
                sub_parts = _split_recursive(piece, max_chars, sep_index + 1)
                if sub_parts:
                    segments.extend(sub_parts[:-1])
                    current = sub_parts[-1]

    if current:
        segments.append(current)
    return segments


def _tail_overlap(text: str, overlap_chars: int) -> str:
    if overlap_chars <= 0 or len(text) <= overlap_chars:
        return text if overlap_chars > 0 else ""
    snippet = text[-overlap_chars:]
    first_space = snippet.find(" ")
    if 0 <= first_space < len(snippet) - 1:
        return snippet[first_space + 1 :].strip()
    return snippet.strip()


def _chunk_single_page(
    text: str, *, chunk_size: int, chunk_overlap: int
) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    raw_segments = _split_recursive(text, max_chars=chunk_size)
    if not raw_segments:
        return []

    chunks: list[str] = []
    for idx, segment in enumerate(raw_segments):
        if idx == 0 or chunk_overlap <= 0:
            chunks.append(segment)
            continue

        overlap = _tail_overlap(chunks[-1], chunk_overlap)
        if overlap and not segment.startswith(overlap):
            combined = f"{overlap}\n{segment}".strip()
            if len(combined) <= chunk_size + chunk_overlap:
                chunks.append(combined)
                continue
        chunks.append(segment)

    return chunks


def chunk_extracted_pages(
    paper_id: uuid.UUID,
    pages: list[ExtractedPage],
    *,
    chunk_size: int = 1200,
    chunk_overlap: int = 200,
) -> list[TextChunk]:
    """Chunk extracted pages while preserving exact paper_id, page_number, and chunk_id."""
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    results: list[TextChunk] = []
    chunk_index = 0

    for page in pages:
        page_chunks = _chunk_single_page(
            page.text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        for content in page_chunks:
            chunk_id = make_chunk_id(paper_id, chunk_index)
            token_estimate = max(1, len(content) // 4)
            results.append(
                TextChunk(
                    chunk_id=chunk_id,
                    paper_id=paper_id,
                    page_number=page.page_number,
                    chunk_index=chunk_index,
                    content=content,
                    token_count=token_estimate,
                )
            )
            chunk_index += 1

    return results
