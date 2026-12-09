import uuid

import pymupdf
import pytest

from app.core.exceptions import BadRequestError, PayloadTooLargeError
from app.ingestion.chunker import chunk_extracted_pages, make_chunk_id
from app.ingestion.pdf_extractor import extract_pdf_content, validate_pdf_bytes


def _build_pdf_bytes(
    pages_text: list[str],
    *,
    title: str | None = None,
    author: str | None = None,
    encrypt_password: str | None = None,
) -> bytes:
    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(72, 72, 520, 750), text)

    metadata: dict[str, str] = {}
    if title is not None:
        metadata["title"] = title
    if author is not None:
        metadata["author"] = author
    if metadata:
        doc.set_metadata(metadata)

    if encrypt_password:
        return doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw=encrypt_password,
            owner_pw="owner-secret",
        )
    return doc.tobytes()


def test_extract_pdf_preserves_pages_and_genuine_metadata() -> None:
    pdf_bytes = _build_pdf_bytes(
        [
            "Page one introduces transformer attention mechanisms.",
            "Page two evaluates retrieval latency across scientific benchmarks.",
        ],
        title="Attention in Research Corpora",
        author="Ada Lovelace; Alan Turing",
    )

    extracted = extract_pdf_content(pdf_bytes)

    assert extracted.page_count == 2
    assert extracted.title == "Attention in Research Corpora"
    assert extracted.authors == ["Ada Lovelace", "Alan Turing"]
    assert [p.page_number for p in extracted.pages] == [1, 2]
    assert "transformer attention" in extracted.pages[0].text
    assert "retrieval latency" in extracted.pages[1].text


def test_extract_pdf_does_not_invent_missing_metadata() -> None:
    pdf_bytes = _build_pdf_bytes(
        ["Only body text without metadata fields."],
        title="Untitled",
        author="",
    )

    extracted = extract_pdf_content(pdf_bytes)

    assert extracted.title is None
    assert extracted.authors is None


def test_extract_pdf_fails_when_no_extractable_text() -> None:
    pdf_bytes = _build_pdf_bytes([""])

    with pytest.raises(ValueError, match="No extractable text"):
        extract_pdf_content(pdf_bytes)


def test_validate_pdf_bytes_rejects_invalid_inputs() -> None:
    valid_pdf = _build_pdf_bytes(["Sample content"])

    with pytest.raises(BadRequestError, match="Only PDF"):
        validate_pdf_bytes(valid_pdf, "notes.txt", max_bytes=1024 * 1024)

    with pytest.raises(BadRequestError, match="empty"):
        validate_pdf_bytes(b"", "empty.pdf", max_bytes=1024 * 1024)

    with pytest.raises(PayloadTooLargeError):
        validate_pdf_bytes(valid_pdf, "big.pdf", max_bytes=10)

    with pytest.raises(BadRequestError, match="signature"):
        validate_pdf_bytes(b"not a pdf", "fake.pdf", max_bytes=1024 * 1024)

    with pytest.raises(BadRequestError, match="corrupted"):
        validate_pdf_bytes(b"%PDF-1.7\ncorrupted-body", "broken.pdf", max_bytes=1024 * 1024)

    encrypted = _build_pdf_bytes(["Secret"], encrypt_password="pw123")
    with pytest.raises(BadRequestError, match="encrypted|Password-protected"):
        validate_pdf_bytes(encrypted, "locked.pdf", max_bytes=1024 * 1024)


def test_chunk_extracted_pages_preserves_provenance_and_overlap() -> None:
    para_a = "Sentence one explains neural retrieval architecture. " * 8
    para_b = "Sentence two measures citation faithfulness across trials. " * 8
    pdf_bytes = _build_pdf_bytes([f"{para_a}\n\n{para_b}", "Page two conclusion."])
    extracted = extract_pdf_content(pdf_bytes)

    paper_id = uuid.uuid4()
    chunks = chunk_extracted_pages(
        paper_id, extracted.pages, chunk_size=260, chunk_overlap=50
    )

    assert len(chunks) >= 3
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.paper_id == paper_id
        assert chunk.chunk_id == make_chunk_id(paper_id, chunk.chunk_index)
        assert chunk.page_number in {1, 2}
    assert chunks[-1].page_number == 2
