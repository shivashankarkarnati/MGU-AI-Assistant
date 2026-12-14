import math
import re

from .chunking_embedding import rerank_pairs


MIN_RELEVANCE_SCORE = 0.34
DATE_LOOKUP_MIN_RELEVANCE_SCORE = 0.20
RANKING_METHOD = (
    "0.50 cross-encoder sigmoid + 0.25 semantic cosine + 0.15 keyword overlap + "
    "0.10 section match; date results additionally require date evidence and matching topic/semester"
)
SEMESTER_MARKER_RE = re.compile(r"\bsemester\s*[-*:]*\s*([il]{1,3}|[1-9])\b", re.I)
DATE_EVIDENCE_RE = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"20\d{2})\b|\b\d{1,2}\s*[-–]\s*\d{1,2}\b",
    re.I,
)
TERM_EQUIVALENTS = {
    "begin": "start",
    "begins": "start",
    "beginning": "start",
    "commence": "start",
    "commences": "start",
    "end": "last",
    "ended": "last",
    "ending": "last",
    "ends": "last",
    "onwards": "start",
    "start": "start",
    "last": "last",
    "examination": "exam",
    "examinations": "exam",
    "exams": "exam",
}
GENERIC_DATE_TERMS = {"date", "duration", "semester", "1", "2", "3", "m", "ed"}


def _normalize_semester_text(value: str) -> str:
    def replace_marker(match: re.Match) -> str:
        marker = match.group(1).casefold().replace("l", "i")
        number = len(marker) if marker in {"i", "ii", "iii"} else marker
        return f"semester {number}"

    normalized = value.casefold()
    normalized = SEMESTER_MARKER_RE.sub(replace_marker, normalized)
    return re.sub(r"\bi7\b", "17", normalized)


def semester_numbers(value: str) -> set[int]:
    return {
        int(marker) if marker.isdigit() else len(marker)
        for marker in re.findall(r"\bsemester\s+([123]|i{1,3})\b", _normalize_semester_text(value))
    }


def _canonical_term(term: str) -> str:
    if term in {"i", "ii", "iii"}:
        return str(len(term))
    return TERM_EQUIVALENTS.get(term, term)


def _terms(value: str) -> set[str]:
    return {_canonical_term(term) for term in re.findall(r"[a-z0-9]+", _normalize_semester_text(value))}


def _is_date_evidence(value: str) -> bool:
    return DATE_EVIDENCE_RE.search(_normalize_semester_text(value)) is not None


def rank_evidence(query: dict, candidates: list[dict], limit: int = 6) -> list[dict]:
    if not candidates:
        return []
    pairs = [(query["original"], item["evidence"].text) for item in candidates]
    raw_reranker_scores = rerank_pairs(pairs)
    ranked = []
    query_terms = {_canonical_term(term) for term in query["terms"]}
    query_topic_terms = query_terms - GENERIC_DATE_TERMS
    semester_number = query.get("semester_number")
    page_semesters = {}
    for candidate in candidates:
        evidence = candidate["evidence"]
        page_key = (evidence.document_id, evidence.page_number)
        page_text = " ".join(filter(None, (
            evidence.text, evidence.heading, evidence.section, evidence.parent_section,
        )))
        page_semesters.setdefault(page_key, set()).update(semester_numbers(page_text))

    for candidate, raw_score in zip(candidates, raw_reranker_scores, strict=True):
        evidence = candidate["evidence"]
        structure = " ".join(filter(None, (evidence.heading, evidence.section, evidence.parent_section)))
        structure_terms = _terms(structure)
        evidence_text = " ".join(filter(None, (evidence.text, structure)))
        evidence_terms = _terms(evidence_text)
        evidence_semesters = semester_numbers(evidence_text)
        page_key = (evidence.document_id, evidence.page_number)
        page_marker_set = page_semesters[page_key]
        topic_match = (
            len(query_topic_terms & evidence_terms) / len(query_topic_terms)
            if query_topic_terms else 1.0
        )
        if query.get("intent") == "date_lookup" and query_topic_terms and topic_match < 0.75:
            continue
        if semester_number is not None:
            if evidence_semesters and semester_number not in evidence_semesters:
                continue
            if not evidence_semesters and page_marker_set and semester_number not in page_marker_set:
                continue

        lexical_score = len(query_terms & _terms(evidence.text)) / max(1, len(query_terms))
        structure_score = len(query_terms & structure_terms) / max(1, len(query_terms))
        reranker_score = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, raw_score))))
        relevance = (
            0.50 * reranker_score
            + 0.25 * candidate["semantic_score"]
            + 0.15 * lexical_score
            + 0.10 * structure_score
        )
        source = evidence.document
        traceability = sum(bool(value) for value in (
            source.original_name, source.version, evidence.page_number, evidence.section or evidence.heading
        )) / 4
        confidence = 0.7 * relevance + 0.3 * traceability
        result = {
            "evidence": evidence,
            "score": relevance,
            "relevance_score": relevance,
            "confidence_score": confidence,
            "components": {
                "semantic": candidate["semantic_score"],
                "keyword": lexical_score,
                "structural": structure_score,
                "cross_encoder": reranker_score,
                "traceability": traceability,
            },
        }

        page_semester_matches = (
                semester_number is not None
                and semester_number in evidence_semesters | page_marker_set
                and (bool(evidence_semesters) or page_marker_set == {semester_number})
        )
        date_lookup_anchor = (
                query.get("intent") == "date_lookup"
                and _is_date_evidence(evidence.text)
                and topic_match >= 0.75
                and (
                    page_semester_matches
                    or (semester_number is None and lexical_score >= 0.60)
                )
        )
        result["minimum_relevance_score"] = (
                DATE_LOOKUP_MIN_RELEVANCE_SCORE if date_lookup_anchor else MIN_RELEVANCE_SCORE
        )
        ranked.append(result)
    ranked.sort(key=lambda result: result["relevance_score"], reverse=True)
    return [
        result for result in ranked
        if result["relevance_score"] >= result["minimum_relevance_score"]
    ][:limit]
