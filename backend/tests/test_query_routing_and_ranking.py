import asyncio
from types import SimpleNamespace

import pytest

from app.llama_generation import generate_answer
from app.nlp_query import process_query, route_question
from app.relevance_ranking import rank_evidence
from app.response import grounded_date_answer


@pytest.mark.parametrize(
    "question",
    [
        "Hello, how are you?",
        "Explain artificial intelligence.",
        "What is Python?",
        "Thanks!",
    ],
)
def test_general_conversation_and_knowledge_routes(question):
    expected = "general_conversation" if "how are" in question.lower() or "thanks" in question.lower() else "general_knowledge"
    assert route_question(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "What is the official MGU MBA examination fee?",
        "When does Semester II end?",
        "According to the document, when is the vacation?",
    ],
)
def test_official_university_questions_use_rag_route(question):
    assert route_question(question) == "university_rag"


@pytest.mark.parametrize("question", ["What about that?", "Python"])
def test_underspecified_questions_request_clarification(question):
    assert route_question(question) == "clarification"


def _candidate(evidence_id, page, text, semantic_score, heading=None):
    document = SimpleNamespace(
        id=1,
        original_name="Almanac.pdf",
        version="1",
        document_type="academic_calendar",
    )
    evidence = SimpleNamespace(
        id=evidence_id,
        document_id=1,
        page_number=page,
        heading=heading,
        section=heading,
        parent_section=None,
        text=text,
        document=document,
    )
    return {"evidence": evidence, "semantic_score": semantic_score}


def test_semester_query_discards_wrong_semester_cross_encoder_hit(monkeypatch):
    monkeypatch.setattr(
        "app.relevance_ranking.rerank_pairs",
        lambda pairs: [4.0, -5.0],
    )
    candidates = [
        _candidate(1, 1, "Last day of Semester I, 24 March 2027", 0.90),
        _candidate(2, 2, "Last day of Semester - ll - I7 (hSeP-2027", 0.65),
    ]

    ranked = rank_evidence(process_query("When does Semester II end?"), candidates)

    assert [item["evidence"].id for item in ranked] == [2]
    assert ranked[0]["minimum_relevance_score"] == 0.20


def test_date_evidence_can_pass_conservative_temporal_threshold(monkeypatch):
    monkeypatch.setattr("app.relevance_ranking.rerank_pairs", lambda pairs: [-7.0] * len(pairs))
    candidates = [
        _candidate(1, 2, "May-2027 1-31 Summer Vacation", 0.687, heading="working days"),
        _candidate(2, 2, "Semester - Il", 0.846),
    ]

    ranked = rank_evidence(
        process_query("What is the duration of the Semester II summer vacation?"),
        candidates,
    )

    assert [item["evidence"].id for item in ranked] == [1]
    assert ranked[0]["minimum_relevance_score"] == 0.20


def test_unrelated_fee_question_does_not_pass_temporal_threshold(monkeypatch):
    monkeypatch.setattr("app.relevance_ranking.rerank_pairs", lambda pairs: [-7.0] * len(pairs))
    candidates = [
        _candidate(1, 1, "Semester I examinations are scheduled for March 2027.", 0.697),
    ]

    assert rank_evidence(
        process_query("What is the official MGU MBA examination fee?"),
        candidates,
    ) == []


def test_semester_end_date_instruction_is_limited_to_end_date_questions(monkeypatch):
    prompts = []

    async def capture_prompt(prompt, temperature):
        prompts.append(prompt)
        return "Generated answer [1]."

    monkeypatch.setattr("app.llama_generation._generate", capture_prompt)
    sources = [{
        "source_number": 1,
        "document_name": "Almanac.pdf",
        "document_version": "1",
        "page_number": 1,
        "heading": "Semester I",
        "section": None,
        "text": "25 March 2027 onwards Semester End Examinations",
    }]

    asyncio.run(generate_answer(
        "When do Semester I examinations begin?",
        "25 March 2027 onwards Semester End Examinations",
        sources,
        [],
    ))
    end_date_source = [{
        **sources[0],
        "heading": "Semester II",
        "text": "Last day of Semester II: 17 September 2027",
    }]
    asyncio.run(generate_answer(
        "When does Semester II end?",
        "Last day of Semester II: 17 September 2027",
        end_date_source,
        [],
    ))

    end_date_rule = "This question asks for the last day of a semester"
    assert end_date_rule not in prompts[0]
    assert end_date_rule in prompts[1]


@pytest.mark.parametrize(
    ("question", "source", "expected"),
    [
        (
            "When does Semester II end?",
            {
                "source_number": 1,
                "text": "Last day of Semester II: 17 September 2027",
            },
            "17 September 2027 [1]",
        ),
        (
            "When do Semester I examinations begin?",
            {
                "source_number": 2,
                "heading": "Semester I",
                "text": "25 March 2027 onwards Semester End Examinations",
            },
            "25 March 2027 [2]",
        ),
        (
            "When is the Sankranthi vacation?",
            {
                "source_number": 3,
                "text": "January-2027 | 12-17 Sankranthi Vacation",
            },
            "12-17 January 2027 [3]",
        ),
        (
            "What is the duration of the Semester II summer vacation?",
            {
                "source_number": 4,
                "text": "May-2027 1-31 Summer Vacation",
            },
            "1-31 May 2027 [4]",
        ),
    ],
)
def test_direct_date_answer_is_extracted_only_from_matching_evidence(question, source, expected):
    sources = [source]
    if "Semester II summer vacation" in question:
        source.update({"document_id": 1, "page_number": 2})
        sources.append({
            "source_number": 5,
            "document_id": 1,
            "page_number": 2,
            "heading": "Semester II",
            "text": "Last day of Semester II: 17 September 2027",
        })
    assert grounded_date_answer(question, sources) == expected


def test_date_answer_extraction_does_not_invent_missing_university_facts():
    assert grounded_date_answer(
        "What is the official MGU MBA examination fee?",
        [{"source_number": 1, "text": "The Almanac lists Semester I examination dates."}],
    ) is None


def test_date_answer_requires_the_requested_semester_in_source_scope():
    assert grounded_date_answer(
        "When do Semester I examinations begin?",
        [{
            "source_number": 1,
            "heading": "Semester II",
            "text": "25 March 2027 onwards Semester End Examinations",
        }],
    ) is None


def test_vacation_date_requires_same_page_requested_semester_context():
    assert grounded_date_answer(
        "What is the duration of the Semester II summer vacation?",
        [
            {
                "source_number": 1,
                "document_id": 1,
                "page_number": 2,
                "text": "May-2027 1-31 Summer Vacation",
            },
            {
                "source_number": 2,
                "document_id": 1,
                "page_number": 2,
                "heading": "Semester I",
                "text": "Last day of Semester I: 24 March 2027",
            },
        ],
    ) is None
