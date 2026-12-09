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
_GLOBAL_NOVELTY_PATTERNS = (
    (
        re.compile(
            r"\b(?:globally novel|novel worldwide|first (?:study|work|paper) ever|never been studied (?:anywhere|before)|no existing (?:research|studies|work) (?:anywhere|exists?))\b",
            re.IGNORECASE,
        ),
        "underexplored within the analyzed workspace collection",
    ),
)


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


def parse_llm_json(raw_content: str) -> dict[str, Any]:
    """Parse a JSON object from LLM output, tolerating markdown code fences."""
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


def build_excerpt(
    source_content: str, candidate_quote: object = None, max_chars: int = 320
) -> str:
    """Return a verbatim excerpt from source_content, validating any suggested quote."""
    if isinstance(candidate_quote, str):
        quote = candidate_quote.strip()
        if quote and quote in source_content:
            return quote[:max_chars]

    normalized = " ".join(source_content.split())
    if len(normalized) <= max_chars:
        return normalized
    clipped = normalized[:max_chars].rsplit(" ", 1)[0].strip()
    return f"{clipped}..."


def resolve_verified_citations(
    raw_cited_ids: object,
    source_map: dict[str, RetrievedSource],
    *,
    raw_quotes: dict[str, Any] | None = None,
    allowed_paper_id: uuid.UUID | None = None,
) -> tuple[list[VerifiedCitation], list[str]]:
    """Resolve cited source IDs strictly against retrieved PostgreSQL sources."""
    if not isinstance(raw_cited_ids, list):
        return [], []

    quotes = raw_quotes if isinstance(raw_quotes, dict) else {}
    verified: list[VerifiedCitation] = []
    rejected: list[str] = []
    seen: set[str] = set()

    for item in raw_cited_ids:
        sid = str(item).strip()
        if not sid or sid in seen:
            continue
        src = source_map.get(sid)
        if src is None or (
            allowed_paper_id is not None and src.paper_id != allowed_paper_id
        ):
            rejected.append(sid)
            continue

        seen.add(sid)
        verified.append(
            VerifiedCitation(
                source_tag=sid,
                chunk_id=src.chunk_id,
                paper_id=src.paper_id,
                paper_title=src.paper_title,
                page_number=src.page_number,
                supporting_excerpt=build_excerpt(src.content, quotes.get(sid)),
                similarity_score=round(src.score, 4),
            )
        )

    if rejected:
        logger.warning(
            "Rejected %d unverified citation identifier(s): %s",
            len(rejected),
            rejected,
        )
    return verified, rejected


def serialize_citations(citations: list[VerifiedCitation]) -> list[dict[str, Any]]:
    """Serialize verified citations to JSON-compatible dicts."""
    return [
        {
            "source_tag": c.source_tag,
            "chunk_id": str(c.chunk_id),
            "paper_id": str(c.paper_id),
            "paper_title": c.paper_title,
            "page_number": c.page_number,
            "supporting_excerpt": c.supporting_excerpt,
            "similarity_score": c.similarity_score,
        }
        for c in citations
    ]


def sanitize_global_novelty_claims(text: str) -> str:
    """Prevent global-novelty overclaims scoped only to uploaded workspace papers."""
    updated = text
    for pattern, replacement in _GLOBAL_NOVELTY_PATTERNS:
        if pattern.search(updated):
            logger.warning("Rewrote unsupported global novelty claim in gap hypothesis.")
            updated = pattern.sub(replacement, updated)
    return updated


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

        if re.match(
            r"^(?:S\d+|chunk[_-].+|paper[_-].+|cite[_-].+|\d+)$",
            token,
            re.IGNORECASE,
        ):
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
    parsed = parse_llm_json(raw_content)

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

    combined_ids: list[str] = [str(item).strip() for item in raw_cited if str(item).strip()]
    for sid in inline_valid:
        if sid not in combined_ids:
            combined_ids.append(sid)

    citations, rejected_list = resolve_verified_citations(
        combined_ids, source_map, raw_quotes=raw_quotes
    )
    rejected_ids = list(dict.fromkeys([*rejected_inline, *rejected_list]))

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
