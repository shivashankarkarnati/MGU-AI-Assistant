import re


ABSTENTION = "The available published MGU documents do not establish this answer."
CITATION_RE = re.compile(r"\[(?:source\s*)?(\d+)\]", re.IGNORECASE)
MONTH_YEAR_RE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s*[-–]\s*(20\d{2})\b",
    re.I,
)
ANSWER_MONTH_RE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b",
    re.I,
)
MONTH_PATTERN = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
SEMESTER_MARKER_RE = re.compile(r"\bsemester\s*[-*:]*\s*(iii|ii|i|[1-9])\b", re.I)
MONTHS = {
    "jan": "January", "feb": "February", "mar": "March", "apr": "April",
    "may": "May", "jun": "June", "jul": "July", "aug": "August",
    "sep": "September", "oct": "October", "nov": "November", "dec": "December",
}


def _semester_number(value: str) -> int:
    marker = value.casefold()
    return int(marker) if marker.isdigit() else len(marker)


def _source_has_semester(source: dict, semester_number: int) -> bool:
    scope = " ".join(
        str(source.get(key) or "")
        for key in ("text", "heading", "section", "parent_section")
    )
    return any(
        _semester_number(match.group(1)) == semester_number
        for match in SEMESTER_MARKER_RE.finditer(scope)
    )


def _same_page_semester_context(source: dict, sources: list[dict], semester_number: int) -> bool:
    document_id = source.get("document_id")
    page_number = source.get("page_number")
    if document_id is None or page_number is None:
        return False
    return any(
        context.get("document_id") == document_id
        and context.get("page_number") == page_number
        and _source_has_semester(context, semester_number)
        for context in sources
    )


def grounded_date_answer(question: str, sources: list[dict]) -> str | None:
    lowered_question = question.casefold()
    requested_semester = SEMESTER_MARKER_RE.search(lowered_question)

    if requested_semester and re.search(r"\b(?:last day|last date|end(?:s|ing)?)\b", lowered_question):
        requested_number = _semester_number(requested_semester.group(1))
        for source in sources:
            match = re.search(
                rf"\blast day of semester\s*[-*:]*\s*(iii|ii|i|[1-9])\s*[:\-]\s*"
                rf"(\d{{1,2}})\s+({MONTH_PATTERN})\s+(20\d{{2}})\b",
                source.get("text", ""),
                re.I,
            )
            if match and _semester_number(match.group(1)) == requested_number:
                return (
                    f"{match.group(2)} {MONTHS[match.group(3)[:3].casefold()]} "
                    f"{match.group(4)} [{source['source_number']}]"
                )

    if re.search(r"\bexam(?:ination)?s?\b", lowered_question) and re.search(
        r"\b(?:begin|begins|beginning|start|starts|starting)\b", lowered_question
    ):
        for source in sources:
            source_scope = " ".join(
                str(source.get(key) or "")
                for key in ("heading", "section", "parent_section")
            )
            if requested_semester and not any(
                _semester_number(match.group(1)) == _semester_number(requested_semester.group(1))
                for match in SEMESTER_MARKER_RE.finditer(source_scope)
            ):
                continue
            match = re.search(
                rf"\b(\d{{1,2}})\s+({MONTH_PATTERN})\s+(20\d{{2}})\s+onwards\b"
                rf".*\bexam(?:ination)?s?\b",
                source.get("text", ""),
                re.I,
            )
            if match:
                return (
                    f"{match.group(1)} {MONTHS[match.group(2)[:3].casefold()]} "
                    f"{match.group(3)} [{source['source_number']}]"
                )

    if re.search(r"\bvacation\b", lowered_question):
        candidates = []
        for source in sources:
            match = re.search(
                rf"\b({MONTH_PATTERN})\s*[-–]\s*(20\d{{2}})\s*\|?\s*"
                rf"(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s+"
                rf"(.{{0,80}}\bvacation\b)",
                source.get("text", ""),
                re.I,
            )
            if not match:
                continue
            event = match.group(5).casefold()
            if requested_semester and not _same_page_semester_context(
                source, sources, _semester_number(requested_semester.group(1))
            ):
                continue
            specific_terms = {
                term for term in ("summer", "sankranthi", "winter", "dasara")
                if term in lowered_question
            }
            if specific_terms and not any(term in event for term in specific_terms):
                continue
            candidates.append((source, match))

        if len(candidates) == 1:
            source, match = candidates[0]
            return (
                f"{match.group(3)}-{match.group(4)} "
                f"{MONTHS[match.group(1)[:3].casefold()]} {match.group(2)} "
                f"[{source['source_number']}]"
            )
    return None


def matches_grounded_date_answer(answer: str, grounded_answer: str | None) -> bool:
    if not grounded_answer:
        return False
    return grounded_answer.casefold() in answer.casefold()


def include_supported_date_year(answer: str, sources: list[dict]) -> str:
    years_by_month = {}
    for source in sources:
        for match in MONTH_YEAR_RE.finditer(source.get("text", "")):
            month_key = match.group(1)[:3].casefold()
            years_by_month.setdefault(month_key, set()).add(match.group(2))

    for match in ANSWER_MONTH_RE.finditer(answer):
        month_key = match.group(1)[:3].casefold()
        years = years_by_month.get(month_key, set())
        if len(years) != 1:
            continue
        year = next(iter(years))
        if re.search(rf"\b{year}\b", answer):
            continue

        month = re.escape(match.group(1))
        month_first = re.compile(
            rf"\b({month}\s+\d{{1,2}}(?:\s*(?:[-–]|to)\s*\d{{1,2}})?)\b",
            re.I,
        )
        updated, count = month_first.subn(rf"\1, {year}", answer, count=1)
        if count:
            return updated
        day_first = re.compile(
            rf"\b(\d{{1,2}}(?:\s*(?:[-–]|to)\s*\d{{1,2}})?\s+{month})\b",
            re.I,
        )
        updated, count = day_first.subn(rf"\1, {year}", answer, count=1)
        if count:
            return updated
    return answer


def _numeric_claim_is_grounded(claim: str, cited_sources: list[dict]) -> bool:
    claim_numbers = set(re.findall(r"\b\d+(?:,\d{3})*(?:\.\d+)?%?\b", CITATION_RE.sub("", claim)))
    if not claim_numbers:
        return True
    source_text = " ".join(source.get("text", "") for source in cited_sources)
    source_numbers = set(re.findall(r"\b\d+(?:,\d{3})*(?:\.\d+)?%?\b", source_text))
    return claim_numbers <= source_numbers


def build_non_rag_response(answer: str, workflow: str, intent: str) -> dict:
    return {
        "answer": answer,
        "citations": [],
        "workflow": workflow,
        "intent": intent,
        "abstained": False,
        "conflicts": [],
        "relevance_score": 0.0,
        "confidence_score": 0.0,
        "confidence_note": "No university evidence was retrieved for this response.",
    }


def build_response(
    answer: str,
    sources: list[dict],
    conflicts: list[dict],
    workflow: str,
    intent: str,
    abstained: bool = False,
    allow_uncited_general: bool = False,
) -> dict:
    if not sources:
        return {
            "answer": ABSTENTION,
            "citations": [],
            "workflow": workflow,
            "intent": intent,
            "abstained": True,
            "conflicts": [],
            "relevance_score": 0.0,
            "confidence_score": 0.0,
            "confidence_note": "Evidence confidence is a traceability heuristic, not factual correctness.",
        }

    metric_sources = sources
    if conflicts:
        conflict_sources = {
            source["source_number"]: source
            for conflict in conflicts
            for source in conflict["sources"]
        }
        source_markers = " ".join(f"[{number}]" for number in sorted(conflict_sources))
        answer = (
            "The retrieved sources contain potentially conflicting information. "
            "I cannot determine which statement is authoritative; compare the cited sources. "
            f"{source_markers}"
        )
    else:
        allowed = {str(source["source_number"]) for source in sources}
        answer = CITATION_RE.sub(
            lambda match: match.group(0) if match.group(1) in allowed else "",
            answer,
        ).strip()
        valid_markers = {
            match.group(1) for match in CITATION_RE.finditer(answer)
            if match.group(1) in allowed
        }
        if not valid_markers and not allow_uncited_general:
            return build_response(ABSTENTION, [], [], workflow, intent, abstained=True)
        cited_claims = []
        for claim in re.split(r"(?<=[.!?])\s+(?!\[\d+\])|\r?\n+", answer):
            if not CITATION_RE.sub("", claim).strip(" \t.!?"):
                continue
            claim_sources = [
                source for source in sources
                if str(source["source_number"]) in {
                    match.group(1) for match in CITATION_RE.finditer(claim)
                }
            ]
            if claim_sources and not _numeric_claim_is_grounded(claim, claim_sources):
                return build_response(ABSTENTION, [], [], workflow, intent, abstained=True)
            if claim_sources:
                cited_claims.append(claim.strip())
            elif allow_uncited_general:
                cited_claims.append(claim.strip())
        answer = " ".join(cited_claims)
        if not answer:
            return build_response(ABSTENTION, [], [], workflow, intent, abstained=True)
        metric_sources = sources
        sources = [
            source for source in sources
            if str(source["source_number"]) in valid_markers
        ]
    citations = [{
        "source_type": source.get("source_type", "internal_document"),
        "source_label": source.get("source_label", "MGU Official Document"),
        "source_name": source.get("source_name", source["document_name"]),
        "document_id": source["document_id"],
        "document_name": source["document_name"],
        "document_type": source["document_type"],
        "version": source["document_version"],
        "page_number": source["page_number"],
        "heading": source["heading"],
        "section": source["section"],
        "subsection": source["subsection"],
        "parent_section": source["parent_section"],
        "evidence_id": source["evidence_id"],
        "text": source["text"],
        "score": source["relevance_score"],
        "relevance_score": source["relevance_score"],
        "confidence_score": source["confidence_score"],
        "score_components": source["score_components"],
        "context_only": source["context_only"],
        "url": source.get("url"),
        "retrieved_at": source.get("retrieved_at"),
    } for source in sources]
    return {
        "answer": answer or ABSTENTION,
        "citations": citations,
        "workflow": workflow,
        "intent": intent,
        "abstained": abstained or bool(conflicts),
        "conflicts": [
            {
                "document_key": conflict.get("document_key"),
                "versions": conflict.get("versions", []),
                "signals": conflict.get("signals", "multiple active versions"),
                "evidence_ids": [source["evidence_id"] for source in conflict["sources"]],
            }
            for conflict in conflicts
        ],
        "relevance_score": metric_sources[0]["relevance_score"] if metric_sources else 0.0,
        "confidence_score": metric_sources[0]["confidence_score"] if metric_sources else 0.0,
        "confidence_note": "Evidence confidence is an uncalibrated traceability heuristic, not factual correctness.",
    }
