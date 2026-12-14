import re
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

from .structure_analysis import analyze_structure


MONTH_LABEL_RE = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s*[-–]\s*20\d{2}\b",
    re.I,
)
DATE_RANGE_RE = re.compile(r"\b\d{1,2}\s*[-–,]\s*\d{1,2}\b")


def _normalize_pdf_ocr_text(value: str) -> str:
    value = re.sub(r"\)(anuary|une)\b", lambda match: "J" + match.group(1), value, flags=re.I)
    value = re.sub(r"\b2a(\d{2})\b", r"20\1", value, flags=re.I)
    value = re.sub(r"\bi7\b", "17", value, flags=re.I)
    value = re.sub(
        r"Last day of Semester\s*[-*]?\s*(?:ll|il|ii)\s*[-*]?\s*(\d{1,2})\s*\(h\s*sep[-–]\s*(20\d{2})",
        lambda match: f"Last day of Semester II: {match.group(1)} September {match.group(2)}",
        value,
        flags=re.I,
    )
    value = re.sub(
        r"Last day of Semester\s*[-*]?\s*i\s*[-*]?\s*(\d{1,2})['’]?\s*h?\s*march[.\s]+(\d{4})",
        lambda match: f"Last day of Semester I: {match.group(1)} March {match.group(2)}",
        value,
        flags=re.I,
    )
    value = re.sub(
        r"\b(\d{1,2})(?:tl'?|'?th|st|nd|rd)\s*march\s*(\d{4})\s+onwards\s+semester end examinations",
        lambda match: f"{match.group(1)} March {match.group(2)} onwards Semester End Examinations",
        value,
        flags=re.I,
    )
    return re.sub(
        r"\b(?:i|1)bth\s*sep[-–]\s*(20\d{2})",
        lambda match: f"18th September {match.group(1)}",
        value,
        flags=re.I,
    )


def _pdf_page_text(page) -> str:
    words = sorted(page.extract_words(), key=lambda word: (word["top"], word["x0"]))
    rows = []
    for word in words:
        row = next(
            (item for item in reversed(rows) if abs(item["top"] - word["top"]) <= 6.0),
            None,
        )
        if row is None:
            rows.append({"top": word["top"], "words": [word]})
            continue
        row["words"].append(word)
        row["top"] = sum(item["top"] for item in row["words"]) / len(row["words"])

    lines = []
    month_labels = []
    for row in rows:
        line = _normalize_pdf_ocr_text(
            " ".join(word["text"] for word in sorted(row["words"], key=lambda item: item["x0"]))
        )
        if MONTH_LABEL_RE.search(line):
            month_labels.append((row["top"], MONTH_LABEL_RE.search(line).group(0)))
        lines.append((row["top"], line))

    extracted = []
    for top, line in lines:
        if DATE_RANGE_RE.search(line) and not MONTH_LABEL_RE.search(line) and month_labels:
            nearest_month = min(month_labels, key=lambda item: abs(item[0] - top))
            if abs(nearest_month[0] - top) <= 24:
                line = f"{nearest_month[1]} | {line}"
        extracted.append(line)
    return "\n".join(extracted)


def extract_document(path: str) -> tuple[list[dict], int]:
    suffix = Path(path).suffix.lower()
    blocks = []
    if suffix == ".pdf":
        try:
            reader = PdfReader(path)
            with pdfplumber.open(path) as pdf:
                blocks = [
                    (index, _pdf_page_text(page) or reader.pages[index - 1].extract_text() or "")
                    for index, page in enumerate(pdf.pages, start=1)
                ]
        except Exception as exc:
            raise RuntimeError(f"PDF extraction failed: {exc}") from exc
    elif suffix == ".docx":
        try:
            from docx import Document as WordDocument

            document = WordDocument(path)
            blocks = [(1, "\n".join(paragraph.text for paragraph in document.paragraphs))]
        except Exception as exc:
            raise RuntimeError(f"DOCX extraction failed: {exc}") from exc
    elif suffix in (".txt", ".md"):
        blocks = [(1, Path(path).read_text(encoding="utf-8", errors="replace"))]
    else:
        raise RuntimeError(f"Unsupported document format: {suffix}")
    return analyze_structure(blocks), len(blocks)
