import re
from collections import Counter


HEADING_RE = re.compile(
    r"^(?:(?:CHAPTER|SECTION|ANNEXURE)\b|(?:\d+(?:\.\d+)*[\)\.]?\s)|(?:[A-Z][A-Z\s]{4,}:?$))",
    re.I,
)
TABLE_ROW_RE = re.compile(
    r"^(?:(?:[a-z)]{3,12}\s*[-–]\s*20\d{2})\s*(?:\|\s*)?)?"
    r"(?:\d{1,2}(?:[a-z]{1,2}['’]?)?\s*[-–,]\s*\d{1,2}|"
    r"\d{1,2}[a-z]{1,2}['’]?|\d{1,2}\s+"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+20\d{2})\s+\S",
    re.I,
)
SEMESTER_LAST_DAY_RE = re.compile(r"\blast day of semester\b", re.I)
SEMESTER_NUMBER_RE = re.compile(
    r"\blast day of semester\s*[-*:]*\s*([il]{1,3}|[1-9])\b",
    re.I,
)

DOCUMENT_TYPES = {
    "regulation": ("regulation", "ordinance", "rules", "examination"),
    "circular": ("circular", "memo", "office order"),
    "notice": ("notice", "notification", "announcement"),
    "examination": ("examination", "semester", "hall ticket", "backlog"),
    "course": ("syllabus", "curriculum", "course outcome", "credit"),
    "academic_calendar": ("academic calendar", "academic year", "schedule", "holiday"),
    "admission": ("admission", "eligibility", "application", "enrolment"),
}


def detect_heading(line: str) -> str | None:
    text = line.strip()
    if len(text) <= 120 and HEADING_RE.match(text):
        return text
    return None


def analyze_structure(blocks: list[tuple[int, str]]) -> list[dict]:
    evidence = []
    current_heading = None
    current_section = None
    parent_section = None
    ordinal = 0

    for page_number, page_text in blocks:
        buffer = []

        def flush():
            nonlocal ordinal
            text = " ".join(buffer).strip()
            if text:
                evidence.append({
                    "page_number": page_number,
                    "heading": current_heading,
                    "section": current_section,
                    "subsection": current_heading if current_heading != current_section else None,
                    "parent_section": parent_section,
                    "text": text,
                    "ordinal": ordinal,
                })
                ordinal += 1
            buffer.clear()

        for line in page_text.splitlines():
            line = line.strip()
            if not line:
                continue
            semester_match = SEMESTER_NUMBER_RE.search(line)
            if semester_match:
                flush()
                marker = semester_match.group(1).casefold().replace("l", "i")
                semester = f"Semester {marker.upper()}"
                current_heading = semester
                current_section = semester
                parent_section = None
                buffer.append(line)
                flush()
            elif TABLE_ROW_RE.match(line) or SEMESTER_LAST_DAY_RE.search(line):
                flush()
                buffer.append(line)
                flush()
            else:
                heading = detect_heading(line)
                if heading:
                    flush()
                    parent_section = current_section
                    current_section = heading
                    current_heading = heading
                else:
                    buffer.append(line)
        flush()
    return evidence


def classify_document(text: str, requested_type: str) -> dict:
    normalized = text.casefold()
    matches = {
        category: sum(normalized.count(term) for term in terms)
        for category, terms in DOCUMENT_TYPES.items()
    }
    predicted = max(matches, key=matches.get)
    evidence_count = matches[predicted]
    classification = predicted if evidence_count else requested_type
    total = sum(matches.values())
    confidence = round(evidence_count / total, 3) if total else 0.0
    return {
        "classification": classification,
        "confidence": confidence,
        "method": "keyword-frequency",
        "signals": dict(Counter({key: value for key, value in matches.items() if value})),
    }
