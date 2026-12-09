from dataclasses import dataclass
import json
import logging
import re
from typing import Any, Literal
import uuid

from app.core.exceptions import ExternalServiceError
from app.retrieval.context_builder import RetrievedSource

logger = logging.getLogger(__name__)

ConfidenceLevel = Literal["high", "medium", "low"]

_BRACKET_TAG_RE = re.compile(r"\[([A-Za-z0-9_:-]+)\]")
_VALID_CONFIDENCE = {"high", "medium", "low"}


@dataclass(slots=True)
class VerifiedCitation:
    """Verified citation backed strictly by a retrieved PostgreSQL DocumentChunk."""

    source_tag: str
    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    paper_title: str
    page_number: int
    supporting_excerpt: str
    similarity_score: float


@dataclass(slots=True)
class PaperUsed:
    """Summary of an authored/cited paper contributing verified evidence."""

    paper_id: uuid.UUID
    title: str
    authors: list[str] | None
    pages_cited: list[int]


@dataclass(slots=True)
class VerifiedRAGResult:
    """Post-verification RAG answer ready for persistence and API response."""

    answer: str
    citations: list[VerifiedCitation]
    papers_used: list[PaperUsed]
    confidence: ConfidenceLevel
    evidence_assessment: str
    insufficient_evidence: bool
    rejected_citation_ids: list[str]


def _extract_json_object(raw_content: str) -> dict[str, Any]:
    text = raw_content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ExternalServiceError(
                "LLM returned malformed output instead of structured JSON."
            )
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ExternalServiceError(
                "LLM returned invalid JSON structure."
            ) from exc

    if not isinstance(parsed, dict):
        raise ExternalServiceError("LLM response JSON must be an object.")
    return parsed


def _build_excerpt(source_content: str, candidate_quote: object, max_chars: int = 320) -> str:
    if isinstance(candidate_quote, str):
        quote = candidate_quote.strip()
        if quote and quote in source_content:
            return quote[:max_chars]

    normalized = " ".join(source_content.split())
    if len(normalized) <= max_chars:
        return normalized
    clipped = normalized[:max_chars].rsplit(" ", 1)[0].strip()
    return f"{clipped}..."


def _sanitize_answer_tags(
    answer: str,
    valid_source_ids: set[str],
) -> tuple[str, list[str], list[str]]:
    """Verify bracketed citation markers in the answer text."""
    referenced_valid: list[str] = []
    rejected_inline: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        token = match.group(1)
        if token in valid_source_ids:
            if token not in referenced_valid:
                referenced_valid.append(token)
            return match.group(0)

        # Strip unverified citation-like markers (e.g., S99, chunk_1, paper-1)
        if re.match(r"^(?:S\d+|chunk[_-].+|paper[_-].+|cite[_-].+|\d+)$", token, re.IGNORECASE):
            if token not in rejected_inline:
                rejected_inline.append(token)
            return ""
        return match.group(0)

    cleaned = _BRACKET_TAG_RE.sub(_replace, answer)
    cleaned = re.sub(r" {2,}", " ", cleaned).strip()
    return cleaned, referenced_valid, rejected_inline


def verify_llm_response(
    raw_content: str,
    source_map: dict[str, RetrievedSource],
) -> VerifiedRAGResult:
    """Parse LLM JSON and verify every citation strictly against retrieved sources."""
    parsed = _extract_json_object(raw_content)

    raw_answer = str(parsed.get("answer") or "").strip()
    raw_cited = parsed.get("cited_source_ids")
    if not isinstance(raw_cited, list):
        raw_cited = []

    raw_quotes = parsed.get("supporting_quotes")
    if not isinstance(raw_quotes, dict):
        raw_quotes = {}

    model_insufficient = bool(parsed.get("insufficient_evidence", False))
    raw_confidence = str(parsed.get("confidence") or "low").strip().lower()
    confidence: ConfidenceLevel = (
        raw_confidence if raw_confidence in _VALID_CONFIDENCE else "low"  # type: ignore[assignment]
    )
    evidence_assessment = str(parsed.get("evidence_assessment") or "").strip()

    valid_keys = set(source_map.keys())
    cleaned_answer, inline_valid, rejected_inline = _sanitize_answer_tags(
        raw_answer, valid_keys
    )

    verified_ids: list[str] = []
    rejected_ids: list[str] = list(rejected_inline)

    for item in raw_cited:
        sid = str(item).strip()
        if not sid:
            continue
        if sid in valid_keys:
            if sid not in verified_ids:
                verified_ids.append(sid)
        elif sid not in rejected_ids:
            rejected_ids.append(sid)

    for sid in inline_valid:
        if sid not in verified_ids:
            verified_ids.append(sid)

    if rejected_ids:
        logger.warning(
            "Rejected %d unverified citation identifier(s): %s",
            len(rejected_ids),
            rejected_ids,
        )

    citations: list[VerifiedCitation] = []
    for sid in verified_ids:
        src = source_map[sid]
        citations.append(
            VerifiedCitation(
                source_tag=sid,
                chunk_id=src.chunk_id,
                paper_id=src.paper_id,
                paper_title=src.paper_title,
                page_number=src.page_number,
                supporting_excerpt=_build_excerpt(src.content, raw_quotes.get(sid)),
                similarity_score=round(src.score, 4),
            )
        )

    insufficient_evidence = model_insufficient or len(citations) == 0
    if insufficient_evidence:
        if confidence == "high":
            confidence = "medium" if citations else "low"
        if not citations:
            confidence = "low"
            if not model_insufficient:
                evidence_assessment = (
                    "Insufficient verified evidence: no retrieved paper passages "
                    "could be verified to support the answer."
                )
                if not cleaned_answer:
                    cleaned_answer = (
                        "There is insufficient verified evidence in the selected "
                        "papers to answer this question."
                    )
                else:
                    cleaned_answer = (
                        "Insufficient verified evidence was found in the selected "
                        "papers to confirm a complete answer.\n\n"
                        f"{cleaned_answer}"
                    )

    if not evidence_assessment:
        evidence_assessment = (
            "Limited or partial evidence found across the retrieved passages."
            if insufficient_evidence
            else f"Answer grounded in {len(citations)} verified passage(s)."
        )

    # Aggregate unique papers actually used in verified citations
    papers_map: dict[uuid.UUID, PaperUsed] = {}
    for citation in citations:
        src = source_map[citation.source_tag]
        if citation.paper_id not in papers_map:
            papers_map[citation.paper_id] = PaperUsed(
                paper_id=citation.paper_id,
                title=citation.paper_title,
                authors=src.authors,
                pages_cited=[citation.page_number],
            )
        else:
            existing_pages = papers_map[citation.paper_id].pages_cited
            if citation.page_number not in existing_pages:
                existing_pages.append(citation.page_number)
                existing_pages.sort()

    return VerifiedRAGResult(
        answer=cleaned_answer,
        citations=citations,
        papers_used=list(papers_map.values()),
        confidence=confidence,
        evidence_assessment=evidence_assessment,
        insufficient_evidence=insufficient_evidence,
        rejected_citation_ids=rejected_ids,
    )
