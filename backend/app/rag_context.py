import re
from collections import defaultdict

from .relevance_ranking import semester_numbers


def _source_payload(result: dict, source_number: int, context_only: bool = False) -> dict:
    evidence = result["evidence"]
    document = evidence.document
    return {
        "source_number": source_number,
        "source_type": "internal_document",
        "source_label": "MGU Official Document",
        "source_name": document.original_name,
        "document_id": document.id,
        "document_key": document.document_key,
        "document_name": document.original_name,
        "document_version": document.version,
        "document_type": document.document_type,
        "page_number": evidence.page_number,
        "heading": evidence.heading,
        "section": evidence.section,
        "subsection": evidence.subsection,
        "parent_section": evidence.parent_section,
        "evidence_id": evidence.id,
        "text": evidence.text,
        "relevance_score": result.get("relevance_score", 0.0),
        "confidence_score": result.get("confidence_score", 0.0),
        "score_components": result.get("components", {}),
        "context_only": context_only,
    }


def _find_conflicting_versions(sources: list[dict]) -> list[dict]:
    versions = defaultdict(dict)
    for source in sources:
        versions[source["document_key"]][source["document_version"]] = source
    return [
        {
            "document_key": key,
            "versions": list(by_version),
            "sources": list(by_version.values()),
        }
        for key, by_version in versions.items()
        if key and len(by_version) > 1
    ]


def _find_numeric_conflicts(sources: list[dict]) -> list[dict]:
    conflicts = []
    for index, first in enumerate(sources):
        first_terms = set(re.findall(r"[a-z]{3,}", first["text"].casefold()))
        first_values = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", first["text"]))
        for second in sources[index + 1:]:
            if first["document_key"] == second["document_key"]:
                continue
            second_terms = set(re.findall(r"[a-z]{3,}", second["text"].casefold()))
            shared = first_terms & second_terms
            if len(shared) < 3 or len(shared) / max(1, min(len(first_terms), len(second_terms))) < 0.45:
                continue
            second_values = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", second["text"]))
            if first_values and second_values and first_values.isdisjoint(second_values):
                conflicts.append({"sources": [first, second], "signals": "overlapping terms with different numeric values"})
    return conflicts


def _find_cross_source_conflicts(sources: list[dict]) -> list[dict]:
    conflicts = []
    for index, first in enumerate(sources):
        first_type = first.get("source_type", "internal_document")
        first_terms = set(re.findall(r"[a-z]{3,}", first.get("text", "").casefold()))
        first_values = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", first.get("text", "")))
        if not first_values:
            continue
        for second in sources[index + 1:]:
            second_type = second.get("source_type", "internal_document")
            if first_type == second_type:
                continue
            second_terms = set(re.findall(r"[a-z]{3,}", second.get("text", "").casefold()))
            shared = first_terms & second_terms
            if (
                len(shared) < 3
                or len(shared) / max(1, min(len(first_terms), len(second_terms))) < 0.45
            ):
                continue
            second_values = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", second.get("text", "")))
            if second_values and first_values != second_values:
                conflicts.append({
                    "sources": [first, second],
                    "signals": "overlapping source text contains differing numeric values",
                })
    return conflicts


def find_source_conflicts(sources: list[dict]) -> list[dict]:
    conflicts = _find_conflicting_versions(sources) + _find_numeric_conflicts(sources)
    existing_pairs = {
        frozenset(source["evidence_id"] for source in conflict["sources"])
        for conflict in conflicts
    }
    for conflict in _find_cross_source_conflicts(sources):
        pair = frozenset(source["evidence_id"] for source in conflict["sources"])
        if pair not in existing_pairs:
            conflicts.append(conflict)
            existing_pairs.add(pair)
    return conflicts


def build_rag_context(
    ranked: list[dict],
    active_evidence: list,
    max_chars: int = 14000,
    query: dict | None = None,
) -> dict:
    sources = []
    included_ids = set()
    context_parts = []
    size = 0

    for result in ranked:
        evidence = result["evidence"]
        if evidence.id in included_ids:
            continue
        source = _source_payload(result, len(sources) + 1)
        block = (
            f"[Source {source['source_number']}: {source['document_name']} v{source['document_version']}, "
            f"page {source['page_number'] or 'not recorded'}, "
            f"{source['heading'] or source['section'] or 'section not recorded'}]\n{source['text']}"
        )
        if size + len(block) > max_chars and context_parts:
            break
        if len(block) > max_chars:
            block = block[:max_chars]
            source["text"] = source["text"][:max_chars]
        sources.append(source)
        context_parts.append(block)
        included_ids.add(evidence.id)
        size += len(block)

        if evidence.parent_section and not (query and query.get("intent") == "date_lookup"):
            parent = next((
                item for item in active_evidence
                if item.id not in included_ids
                and item.document_id == evidence.document_id
                and item.heading == evidence.parent_section
            ), None)
            if parent:
                parent_source = _source_payload({"evidence": parent}, len(sources) + 1, context_only=True)
                parent_block = (
                    f"[Source {parent_source['source_number']}: {parent_source['document_name']} "
                    f"v{parent_source['document_version']}, page {parent_source['page_number'] or 'not recorded'}, "
                    f"parent section]\n{parent_source['text']}"
                )
                if size + len(parent_block) <= max_chars:
                    sources.append(parent_source)
                    context_parts.append(parent_block)
                    included_ids.add(parent.id)
                    size += len(parent_block)

        semester_number = query.get("semester_number") if query else None
        evidence_semesters = semester_numbers(" ".join(filter(None, (
            evidence.text, evidence.heading, evidence.section, evidence.parent_section,
        ))))
        if semester_number is not None and semester_number not in evidence_semesters:
            page_headings = [
                item for item in active_evidence
                if item.id not in included_ids
                and item.document_id == evidence.document_id
                and item.page_number == evidence.page_number
                and semester_numbers(
                    " ".join(filter(None, (
                        item.text, item.heading, item.section, item.parent_section,
                    )))
                ) == {semester_number}
                and "semester" in " ".join(filter(None, (item.text, item.heading))).casefold()
            ]
            page_heading = min(page_headings, key=lambda item: len(item.text)) if page_headings else None
            if page_heading:
                heading_source = _source_payload(
                    {"evidence": page_heading}, len(sources) + 1, context_only=True
                )
                heading_block = (
                    f"[Source {heading_source['source_number']}: {heading_source['document_name']} "
                    f"v{heading_source['document_version']}, page {heading_source['page_number'] or 'not recorded'}, "
                    f"semester heading context]\n{heading_source['text']}"
                )
                if size + len(heading_block) <= max_chars:
                    sources.append(heading_source)
                    context_parts.append(heading_block)
                    included_ids.add(page_heading.id)
                    size += len(heading_block)

    conflicts = find_source_conflicts(sources)
    return {
        "context": "\n\n".join(context_parts),
        "sources": sources,
        "conflicts": conflicts,
    }
