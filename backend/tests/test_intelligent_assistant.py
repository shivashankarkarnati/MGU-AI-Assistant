import json

import pytest

from app import main, web_search
from app.nlp_query import route_question
from app.web_search import WebSearchOutcome


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Hi bro", "general_conversation"),
        ("How are you?", "general_conversation"),
        ("Tell me a joke", "general_conversation"),
        ("Explain Python", "general_knowledge"),
        ("What is artificial intelligence?", "general_knowledge"),
        ("What are the latest AI developments?", "web_research"),
        ("Research recent advancements in RAG", "web_research"),
        ("Tell me about MGU and compare it with other universities", "mixed_query"),
        ("Compare MGU information with general educational information", "mixed_query"),
        ("What courses are available at MGU?", "hybrid_university"),
    ],
)
def test_intelligent_route_categories(question, expected):
    assert route_question(question) == expected


def test_follow_up_uses_conversation_context():
    assert route_question(
        "What courses are available there?",
        "User: Tell me about MGU.\nAssistant: MGU is in Nalgonda.",
    ) == "hybrid_university"
    assert route_question(
        "Explain that in simpler terms.",
        "User: Explain Python.\nAssistant: Python is a programming language.",
    ) == "general_knowledge"


def test_general_research_searches_public_sources_without_domain_restriction(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-token")
    requests = []

    async def search(question, api_key, timeout, count, allowed_domains):
        assert allowed_domains is None
        return [{
            "title": "AI research source",
            "url": "https://example.org/ai-research",
            "raw_content": (
                "Recent artificial intelligence research describes advances in retrieval augmented "
                "generation and evaluates current model architectures. "
                "The latest developments compare model performance and deployment approaches. "
                "Researchers evaluate recent retrieval systems across multiple current benchmarks."
            ),
            "score": 0.9,
        }]

    monkeypatch.setattr(web_search, "_tavily_search", search)
    outcome = __import__("asyncio").run(web_search.search_research_web("Latest AI developments"))

    assert outcome.status == "ok"
    assert outcome.sources[0]["source_type"] == "external_reference"
    assert outcome.sources[0]["url"] == "https://example.org/ai-research"


def test_stream_chat_emits_real_status_and_result(client, normal_account, monkeypatch):
    async def fake_knowledge(question, history=""):
        return "Python is a high-level programming language."

    monkeypatch.setattr(main, "generate_knowledge_answer", fake_knowledge)
    response = client.post(
        "/api/chat/stream",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Explain Python"},
    )

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.split("\n\n")
        if line.startswith("data: ")
    ]
    assert events[0] == {"type": "status", "message": "Thinking..."}
    result = events[-1]
    assert result["type"] == "result"
    assert result["route"] == "general_knowledge"
    assert result["workflow"] == "general_knowledge"
    assert result["conversation_id"]
    assert result["answer"] == "Python is a high-level programming language."


def test_university_rag_stream_does_not_repeat_document_search_status(
    client,
    normal_account,
    monkeypatch,
):
    evidence = {
        "source_number": 1,
        "source_type": "internal_document",
        "source_label": "MGU Official Document",
        "source_name": "Almanac.pdf",
        "document_id": 1,
        "document_key": "almanac",
        "document_name": "Almanac.pdf",
        "document_version": "1",
        "document_type": "academic_calendar",
        "page_number": 1,
        "heading": "Semester I",
        "section": "Examinations",
        "subsection": None,
        "parent_section": None,
        "evidence_id": 1,
        "text": "25 March 2027 onwards Semester End Examinations",
        "relevance_score": 0.9,
        "confidence_score": 0.9,
        "score_components": {},
        "context_only": False,
    }

    async def fake_generate(question, context, sources, conflicts):
        return "Semester I examinations begin on 25 March 2027 [1]."

    monkeypatch.setattr(main, "searchable_evidence", lambda db: [object()])
    monkeypatch.setattr(
        main,
        "_retrieve_and_build",
        lambda question, evidence_rows, retrieval_query=None: (
            {"intent": "date_lookup", "semester_number": 1},
            [],
            {"context": evidence["text"], "sources": [evidence], "conflicts": []},
        ),
    )
    monkeypatch.setattr(main, "generate_answer", fake_generate)
    response = client.post(
        "/api/chat/stream",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "When do M.Ed. Semester I examinations start?"},
    )
    events = [
        json.loads(line[6:])
        for line in response.text.split("\n\n")
        if line.startswith("data: ")
    ]
    statuses = [event["message"] for event in events if event["type"] == "status"]
    assert statuses == [
        "Searching university documents...",
        "Analyzing retrieved evidence...",
        "Generating answer...",
    ]


def test_web_research_stream_reports_only_actual_search_stages(client, normal_account, monkeypatch):
    source = {
        "source_number": 1,
        "source_type": "external_reference",
        "source_label": "External Reference",
        "source_name": "AI source",
        "document_id": None,
        "document_key": "web:test",
        "document_name": "AI source",
        "document_version": None,
        "document_type": "website",
        "page_number": None,
        "heading": None,
        "section": None,
        "subsection": None,
        "parent_section": None,
        "evidence_id": "web-test",
        "text": "Recent RAG research compares retrieval and generation approaches for current AI systems.",
        "url": "https://example.org/rag",
        "retrieved_at": "2026-12-10T12:00:00+00:00",
        "relevance_score": 0.9,
        "confidence_score": 0.0,
        "score_components": {},
        "context_only": False,
    }

    async def fake_search(question):
        return WebSearchOutcome([source], "ok")

    async def fake_generate(question, sources, history=""):
        assert sources[0]["url"] == "https://example.org/rag"
        return "Recent RAG research uses retrieval and generation [1]."

    monkeypatch.setattr(main, "search_research_web", fake_search)
    monkeypatch.setattr(main, "generate_research_answer", fake_generate)
    response = client.post(
        "/api/chat/stream",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Research recent advancements in RAG"},
    )
    events = [
        json.loads(line[6:])
        for line in response.text.split("\n\n")
        if line.startswith("data: ")
    ]
    statuses = [event["message"] for event in events if event["type"] == "status"]
    assert statuses == [
        "Searching the web...",
        "Reading relevant sources...",
        "Analyzing information...",
        "Preparing your answer...",
    ]
    assert events[-1]["route"] == "web_research"
    assert events[-1]["citations"][0]["url"] == "https://example.org/rag"


def test_web_research_missing_key_returns_safe_external_abstention(
    client,
    normal_account,
    monkeypatch,
):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    response = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "What are the latest AI developments?"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["workflow"] == "web_research"
    assert result["abstained"] is True
    assert result["web_search_status"] == "not_configured"
    assert "published MGU documents" not in result["answer"]


def test_mixed_query_keeps_general_claims_and_allows_general_knowledge(
    client,
    normal_account,
    monkeypatch,
):
    source = {
        "source_number": 1,
        "source_type": "official_website",
        "source_label": "MGU Official Website",
        "source_name": "MGU overview",
        "document_id": None,
        "document_key": "web:mgu",
        "document_name": "MGU overview",
        "document_version": None,
        "document_type": "website",
        "page_number": None,
        "heading": None,
        "section": None,
        "subsection": None,
        "parent_section": None,
        "evidence_id": "web-mgu",
        "text": "Mahatma Gandhi University is located in Nalgonda.",
        "url": "https://mguniversity.ac.in/about",
        "retrieved_at": "2026-12-10T12:00:00+00:00",
        "relevance_score": 0.9,
        "confidence_score": 0.0,
        "score_components": {},
        "context_only": False,
    }

    async def fake_search(question, start_number=1):
        return WebSearchOutcome([source], "ok")

    async def fake_answer(question, context, sources, conflicts, allow_general_knowledge=False):
        assert allow_general_knowledge is True
        return (
            "Machine learning is a method for learning patterns from data. "
            "MGU is located in Nalgonda [1]."
        )

    monkeypatch.setattr(main, "search_university_web", fake_search)
    monkeypatch.setattr(main, "generate_answer", fake_answer)
    response = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Tell me about MGU and explain machine learning"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["route"] == "mixed_query"
    assert "Machine learning is a method" in result["answer"]
    assert "MGU is located in Nalgonda [1]" in result["answer"]
    assert result["citations"][0]["url"] == "https://mguniversity.ac.in/about"
