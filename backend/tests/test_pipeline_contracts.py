from app.response import ABSTENTION, build_response, include_supported_date_year
from app.document_processing import _normalize_pdf_ocr_text
from app.structure_analysis import analyze_structure, classify_document
from app.chunking_embedding import chunk_sections


def test_structure_preserves_page_and_heading_locations():
    sections = analyze_structure([
        (1, "CHAPTER 1\nRules apply to all students."),
        (2, "1.1 Eligibility\nStudents must register."),
    ])
    assert sections[0]["page_number"] == 1
    assert sections[0]["section"] == "CHAPTER 1"
    assert sections[1]["page_number"] == 2
    assert sections[1]["heading"] == "1.1 Eligibility"


def test_chunks_preserve_source_metadata_and_overlap():
    words = [f"word{i}" for i in range(500)]
    source = {
        "page_number": 3,
        "heading": "Eligibility",
        "section": "2.1 Eligibility",
        "subsection": None,
        "parent_section": "Chapter 2",
        "text": " ".join(words),
    }
    chunks = chunk_sections([source])
    assert len(chunks) == 3
    assert chunks[0]["page_number"] == 3
    assert chunks[0]["section"] == "2.1 Eligibility"
    assert chunks[0]["text"].split()[-36:] == chunks[1]["text"].split()[:36]


def test_document_classification_reports_keyword_method_and_separate_score():
    result = classify_document("Examination regulations for each semester.", "other")
    assert result["classification"] in {"regulation", "examination"}
    assert 0.0 <= result["confidence"] <= 1.0
    assert result["method"] == "keyword-frequency"


def test_response_abstains_without_sources():
    response = build_response("Unsupported claim", [], [], "university_rag", "fact")
    assert response["answer"] == ABSTENTION
    assert response["citations"] == []
    assert response["abstained"] is True


def test_response_removes_unretrieved_citation_markers():
    source = {
        "source_number": 1,
        "document_id": 12,
        "document_name": "Regulations.pdf",
        "document_type": "regulation",
        "document_version": "2",
        "page_number": 7,
        "heading": "Eligibility",
        "section": "2.1",
        "subsection": None,
        "parent_section": "Chapter 2",
        "evidence_id": 41,
        "text": "Candidates must satisfy the published eligibility criteria.",
        "relevance_score": 0.82,
        "confidence_score": 0.77,
        "score_components": {"semantic": 0.9},
        "context_only": False,
    }
    response = build_response(
        "Candidates must qualify [1]. Unverified claim [99].",
        [source],
        [],
        "university_rag",
        "fact",
    )
    assert "[1]" in response["answer"]
    assert "[99]" not in response["answer"]
    assert "Unverified claim" not in response["answer"]
    assert response["citations"][0]["document_name"] == "Regulations.pdf"
    assert response["citations"][0]["page_number"] == 7


def test_response_does_not_attach_retrieved_citations_to_uncited_claims():
    source = {
        "source_number": 1,
        "document_id": 12,
        "document_name": "Regulations.pdf",
        "document_type": "regulation",
        "document_version": "2",
        "page_number": 7,
        "heading": "Eligibility",
        "section": "2.1",
        "subsection": None,
        "parent_section": "Chapter 2",
        "evidence_id": 41,
        "text": "Candidates must satisfy the published eligibility criteria.",
        "relevance_score": 0.82,
        "confidence_score": 0.77,
        "score_components": {"semantic": 0.9},
        "context_only": False,
    }
    response = build_response(
        "Candidates must qualify based on prior knowledge.",
        [source],
        [],
        "university_rag",
        "fact",
    )
    assert response["answer"] == ABSTENTION
    assert response["citations"] == []
    assert response["abstained"] is True


def test_response_keeps_a_citation_after_sentence_punctuation():
    source = {
        "source_number": 1,
        "document_id": 12,
        "document_name": "Test fixture.txt",
        "document_type": "other",
        "document_version": "1",
        "page_number": 1,
        "heading": "Attendance",
        "section": "Attendance",
        "subsection": None,
        "parent_section": None,
        "evidence_id": 41,
        "text": "The attendance threshold is exactly 75 percent.",
        "relevance_score": 0.82,
        "confidence_score": 0.77,
        "score_components": {},
        "context_only": False,
    }

    response = build_response(
        "The attendance threshold is 75 percent. [1]",
        [source],
        [],
        "university_rag",
        "factual_lookup",
    )

    assert response["abstained"] is False
    assert "75 percent" in response["answer"]
    assert response["citations"][0]["evidence_id"] == 41


def test_response_abstains_on_a_bare_citation_marker():
    source = {
        "source_number": 1,
        "document_id": 12,
        "document_name": "Test fixture.txt",
        "document_type": "other",
        "document_version": "1",
        "page_number": 1,
        "heading": "Attendance",
        "section": "Attendance",
        "subsection": None,
        "parent_section": None,
        "evidence_id": 41,
        "text": "The attendance threshold is exactly 75 percent.",
        "relevance_score": 0.82,
        "confidence_score": 0.77,
        "score_components": {},
        "context_only": False,
    }

    response = build_response(
        "[1]",
        [source],
        [],
        "university_rag",
        "factual_lookup",
    )

    assert response["answer"] == ABSTENTION
    assert response["citations"] == []
    assert response["abstained"] is True


def test_date_response_adds_only_a_year_supported_by_source_text():
    source = {"text": "January-2027 | 12-17 Sankranthi Vacation"}

    assert include_supported_date_year(
        "The vacation is from January 12-17 [1].",
        [source],
    ) == "The vacation is from January 12-17, 2027 [1]."
    assert include_supported_date_year(
        "The vacation is from January 12-17 [1].",
        [{"text": "January-2026 and January-2027"}],
    ) == "The vacation is from January 12-17 [1]."


def test_pdf_ocr_date_lines_are_normalized_without_changing_their_values():
    assert _normalize_pdf_ocr_text(
        "Last day of Semester - ll - I7 (hSeP-2027"
    ) == "Last day of Semester II: 17 September 2027"
    assert _normalize_pdf_ocr_text(
        "25tl' March 2027 onwards Semester End Examinations"
    ) == "25 March 2027 onwards Semester End Examinations"


def test_response_abstains_when_generated_numeric_claim_is_not_in_its_citation():
    source = {
        "source_number": 1,
        "document_id": 12,
        "document_name": "Almanac.pdf",
        "document_type": "academic_calendar",
        "document_version": "1",
        "page_number": 2,
        "heading": "Semester II",
        "section": "Semester II",
        "subsection": None,
        "parent_section": None,
        "evidence_id": 41,
        "text": "Last day of Semester II: 17 September 2027.",
        "relevance_score": 0.82,
        "confidence_score": 0.77,
        "score_components": {},
        "context_only": False,
    }

    response = build_response(
        "Semester II ends on 30 September 2027 [1].",
        [source],
        [],
        "university_rag",
        "date_lookup",
    )

    assert response["answer"] == ABSTENTION
    assert response["citations"] == []
    assert response["abstained"] is True
