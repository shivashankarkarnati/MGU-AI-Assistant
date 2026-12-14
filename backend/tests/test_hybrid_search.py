import asyncio
import json

import httpx
import pytest

from app import main, web_search
from app.rag_context import find_source_conflicts
from app.web_search import WebSearchOutcome


@pytest.mark.parametrize(
    ("question", "expected_route"),
    [
        ("Hi, how are you?", "general_conversation"),
        ("Explain Python", "general_knowledge"),
        ("Explain artificial intelligence", "general_knowledge"),
        ("When does M.Ed. Semester I end?", "university_rag"),
        ("What is the official MGU MBA examination fee?", "university_rag"),
        ("Tell me about Mahatma Gandhi University, Nalgonda.", "hybrid_university"),
        ("What courses does MGU offer?", "hybrid_university"),
        ("What colleges and departments are available?", "hybrid_university"),
    ],
)
def test_query_router_selects_three_expected_routes(question, expected_route):
    from app.nlp_query import route_question

    assert route_question(question) == expected_route


def test_web_search_uses_allowlisted_fetched_content_and_prioritizes_official_domains(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-token")
    monkeypatch.setenv("MGU_OFFICIAL_DOMAINS", "mguniversity.ac.in")
    monkeypatch.setenv("MGU_AUTHORITATIVE_DOMAINS", "ugc.gov.in")
    results = [
        {
            "title": "External university reference",
            "url": "https://ugc.gov.in/mgu",
            "content": "Untrusted Tavily snippet must not be used.",
            "raw_content": (
                "The University Grants Commission lists Mahatma Gandhi University in Nalgonda "
                "among recognized institutions. This page contains public information "
                "about higher education."
            ),
            "score": 0.9,
        },
        {
            "title": "Mahatma Gandhi University",
            "url": "https://mguniversity.ac.in/about",
            "content": "A second Tavily snippet that must not be used.",
            "raw_content": (
                "Mahatma Gandhi University is located in Nalgonda. "
                "The university supports academic programmes and research in the region."
            ),
            "score": 0.7,
        },
        {
            "title": "Unapproved host",
            "url": "https://example.com/mgu",
            "content": "Should not be included.",
            "raw_content": "This unapproved host mentions Mahatma Gandhi University in Nalgonda. " * 3,
        },
    ]
    requests = []

    def handle_request(request):
        requests.append(request)
        return httpx.Response(200, json={"results": results})

    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handle_request)
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(web_search.httpx, "AsyncClient", mock_async_client)
    outcome = asyncio.run(web_search.search_university_web(
        "Tell me about Mahatma Gandhi University, Nalgonda.",
        start_number=4,
    ))

    assert outcome.status == "ok"
    assert len(requests) == 1
    request = requests[0]
    request_body = json.loads(request.content)
    assert str(request.url) == "https://api.tavily.com/search"
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer test-token"
    assert request_body["query"] == "Tell me about Mahatma Gandhi University, Nalgonda."
    assert request_body["include_raw_content"] == "text"
    assert request_body["include_answer"] is False
    assert request_body["include_domains"] == ["mguniversity.ac.in", "ugc.gov.in"]
    assert request_body["include_domains_mode"] == "restrict"
    assert "test-token" not in request.content.decode()
    assert [source["source_number"] for source in outcome.sources] == [4, 5]
    assert outcome.sources[0]["source_type"] == "official_website"
    assert outcome.sources[0]["source_label"] == "MGU Official Website"
    assert outcome.sources[0]["url"] == "https://mguniversity.ac.in/about"
    assert outcome.sources[0]["retrieved_at"]
    assert "located in Nalgonda" in outcome.sources[0]["text"]
    assert "Tavily snippet" not in " ".join(source["text"] for source in outcome.sources)
    assert [source["url"] for source in outcome.sources] == [
        "https://mguniversity.ac.in/about",
        "https://ugc.gov.in/mgu",
    ]


def test_web_search_requires_https_and_an_allowlisted_host():
    allowed = ("mguniversity.ac.in",)
    for url in (
        "http://mguniversity.ac.in/about",
        "https://mguniversity.ac.in.evil.example/about",
        "https://127.0.0.1/about",
        "https://user@mguniversity.ac.in/about",
    ):
        with pytest.raises(ValueError):
            web_search._validate_public_url(url, allowed)


def test_web_search_reports_missing_credentials_without_network_calls(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    async def should_not_search(*args, **kwargs):
        raise AssertionError("Search must not run without an API key.")

    monkeypatch.setattr(web_search, "_tavily_search", should_not_search)
    outcome = asyncio.run(web_search.search_university_web("Tell me about MGU"))

    assert outcome.status == "not_configured"
    assert outcome.sources == []


@pytest.mark.parametrize(
    ("status_code", "expected_status"),
    [(429, "rate_limited"), (401, "unauthorized"), (403, "unauthorized"), (500, "unavailable")],
)
def test_web_search_reports_tavily_api_errors_safely(
    monkeypatch, status_code, expected_status,
):
    monkeypatch.setenv("TAVILY_API_KEY", "test-token")

    def handle_request(request):
        return httpx.Response(status_code, headers={"Retry-After": "30"}, json={"detail": "error"})

    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handle_request)
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(web_search.httpx, "AsyncClient", mock_async_client)
    outcome = asyncio.run(web_search.search_university_web("Tell me about MGU"))

    assert outcome.status == expected_status
    assert outcome.sources == []


def test_web_search_reports_tavily_timeout_safely(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-token")

    async def timeout(*args, **kwargs):
        raise httpx.TimeoutException("provider timeout")

    monkeypatch.setattr(web_search, "_tavily_search", timeout)
    outcome = asyncio.run(web_search.search_university_web("Tell me about MGU"))

    assert outcome.status == "unavailable"
    assert outcome.sources == []


def test_web_search_ignores_tavily_snippets_without_raw_page_content(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-token")

    async def search(question, api_key, timeout, count, allowed_domains):
        return [{
            "title": "MGU source",
            "url": "https://mguniversity.ac.in/about",
            "content": "A snippet that mentions Mahatma Gandhi University in Nalgonda.",
        }]

    monkeypatch.setattr(web_search, "_tavily_search", search)
    outcome = asyncio.run(web_search.search_university_web("Tell me about MGU"))

    assert outcome.status == "no_results"
    assert outcome.sources == []


def _external_source(number, source_type, text, url):
    return {
        "source_number": number,
        "source_type": source_type,
        "source_label": "MGU Official Website" if source_type == "official_website" else "External Reference",
        "source_name": "MGU page",
        "document_id": None,
        "document_key": f"web:{number}",
        "document_name": "MGU page",
        "document_version": None,
        "document_type": "website",
        "page_number": None,
        "heading": "Library",
        "section": "Library",
        "subsection": None,
        "parent_section": None,
        "evidence_id": f"web-{number}",
        "text": text,
        "url": url,
        "retrieved_at": "2026-12-09T12:00:00+00:00",
        "relevance_score": 0.8,
        "confidence_score": 0.0,
        "score_components": {"fetched_page_content": 1.0},
        "context_only": False,
    }


def test_conflict_detector_flags_differing_current_and_external_values():
    sources = [
        _external_source(
            1,
            "official_website",
            "Mahatma Gandhi University library opening date is 15 June 2025.",
            "https://mguniversity.ac.in/library",
        ),
        _external_source(
            2,
            "external_reference",
            "Mahatma Gandhi University library opening date is 15 June 2026.",
            "https://ugc.gov.in/mgu-library",
        ),
    ]

    conflicts = find_source_conflicts(sources)

    assert len(conflicts) == 1
    assert conflicts[0]["sources"] == sources
    assert "differing numeric values" in conflicts[0]["signals"]


def test_hybrid_route_returns_external_citations_to_admin_and_user(
    client, admin_headers, normal_account, monkeypatch,
):
    source = _external_source(
        1,
        "official_website",
        "Mahatma Gandhi University is located in Nalgonda and offers higher education.",
        "https://mguniversity.ac.in/about",
    )

    async def fake_search(question, start_number=1):
        result = dict(source)
        result["source_number"] = start_number
        return WebSearchOutcome([result], "ok")

    async def fake_answer(question, context, sources, conflicts):
        assert "offers higher education" in context
        assert sources[0]["url"] == "https://mguniversity.ac.in/about"
        return "Mahatma Gandhi University is located in Nalgonda [1]."

    monkeypatch.setattr(main, "search_university_web", fake_search)
    monkeypatch.setattr(main, "generate_answer", fake_answer)

    admin_result = client.post(
        "/api/admin/rag-test",
        headers=admin_headers,
        json={"question": "Tell me about Mahatma Gandhi University, Nalgonda."},
    )
    user_result = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Tell me about Mahatma Gandhi University, Nalgonda."},
    )

    assert admin_result.status_code == 200
    assert user_result.status_code == 200
    for result in (admin_result.json(), user_result.json()):
        assert result["workflow"] == "hybrid_university"
        assert result["abstained"] is False
        assert result["citations"][0]["source_type"] == "official_website"
        assert result["citations"][0]["url"] == "https://mguniversity.ac.in/about"
        assert result["citations"][0]["retrieved_at"]


def test_hybrid_provider_failure_abstains_without_sources(
    client, admin_headers, normal_account, monkeypatch,
):
    async def failed_search(question, start_number=1):
        return WebSearchOutcome([], "unavailable")

    monkeypatch.setattr(main, "search_university_web", failed_search)
    payload = {"question": "Tell me about Mahatma Gandhi University, Nalgonda."}
    response = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json=payload,
    )
    admin_response = client.post(
        "/api/admin/rag-test",
        headers=admin_headers,
        json=payload,
    )

    assert response.status_code == 200
    assert admin_response.status_code == 200
    for result in (response.json(), admin_response.json()):
        assert result["workflow"] == "hybrid_university"
        assert result["abstained"] is True
        assert result["citations"] == []
        assert "could not verify" in result["answer"].casefold()
        assert result["web_search_status"] == "unavailable"


def test_official_missing_evidence_uses_web_but_general_routes_do_not(
    client, normal_account, monkeypatch,
):
    async def unexpected_search(*args, **kwargs):
        raise AssertionError("Web search must not run for general routes.")

    async def official_search(question, start_number=1):
        return WebSearchOutcome([], "not_configured")

    async def fake_conversation(question):
        return f"Real conversation route for: {question}"

    monkeypatch.setattr(main, "search_university_web", unexpected_search)
    async def fake_knowledge(question, history=""):
        return f"Knowledge answer for: {question}"

    monkeypatch.setattr(main, "generate_knowledge_answer", fake_knowledge)
    monkeypatch.setattr(main, "generate_conversational_answer", fake_conversation)
    headers = {"Authorization": f"Bearer {normal_account['access_token']}"}

    general = client.post(
        "/api/chat",
        headers=headers,
        json={"question": "Explain Python"},
    )
    monkeypatch.setattr(main, "search_university_web", official_search)
    official = client.post(
        "/api/chat",
        headers=headers,
        json={"question": "What is the official MGU MBA examination fee?"},
    )

    assert general.status_code == 200
    assert general.json()["workflow"] == "general_knowledge"
    assert "Explain Python" in general.json()["answer"]
    assert official.status_code == 200
    assert official.json()["workflow"] == "university_rag"
    assert official.json()["abstained"] is True
    assert official.json()["citations"] == []


def test_hybrid_conflict_response_cites_both_sources_without_llm_selection(
    client, normal_account, monkeypatch,
):
    sources = [
        _external_source(
            1,
            "official_website",
            "Mahatma Gandhi University library opening date is 15 June 2025.",
            "https://mguniversity.ac.in/library",
        ),
        _external_source(
            2,
            "external_reference",
            "Mahatma Gandhi University library opening date is 15 June 2026.",
            "https://ugc.gov.in/mgu-library",
        ),
    ]

    async def fake_search(question, start_number=1):
        result_sources = [dict(source) for source in sources]
        for index, source in enumerate(result_sources, start=start_number):
            source["source_number"] = index
        return WebSearchOutcome(result_sources, "ok")

    async def should_not_generate(*args, **kwargs):
        raise AssertionError("Conflicting evidence must be surfaced, not silently selected.")

    monkeypatch.setattr(main, "search_university_web", fake_search)
    monkeypatch.setattr(main, "generate_answer", should_not_generate)
    response = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Tell me about Mahatma Gandhi University library opening date."},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["abstained"] is True
    assert len(result["citations"]) == 2
    assert "[1]" in result["answer"] and "[2]" in result["answer"]
    assert "conflicting information" in result["answer"]
