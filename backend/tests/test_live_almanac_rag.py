import os
import re
from pathlib import Path

import httpx
import pytest

from app.llama_generation import OLLAMA_MODEL, OLLAMA_URL
from app.main import SessionLocal
from app.models import Document, Evidence
from app.response import ABSTENTION


ALMANAC_PATH = os.getenv("MGU_ALMANAC_TEST_PDF")


def _assert_date_answer(answer: str, day: int, month: str) -> None:
    assert re.search(rf"\b{day}(?:st|nd|rd|th)?\b", answer, re.I), answer
    assert re.search(rf"\b{month}\b", answer, re.I), answer
    assert "2027" in answer, answer


@pytest.mark.skipif(
    not ALMANAC_PATH or not Path(ALMANAC_PATH).is_file(),
    reason="Set MGU_ALMANAC_TEST_PDF to the user-provided M.Ed. Almanac PDF",
)
def test_real_almanac_rag_and_conversation_workflows(client, admin_headers, normal_account):
    try:
        tags_response = httpx.get(f"{OLLAMA_URL.rstrip('/')}/api/tags", timeout=3)
        tags_response.raise_for_status()
        available_models = {model["name"].split(":")[0] for model in tags_response.json()["models"]}
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pytest.skip("Ollama is unavailable; live Almanac generation requires the configured local model")
    if OLLAMA_MODEL.split(":")[0] not in available_models:
        pytest.skip(f"The configured Ollama model {OLLAMA_MODEL!r} is not installed")

    pdf_path = Path(ALMANAC_PATH)
    with pdf_path.open("rb") as pdf_file:
        uploaded = client.post(
            "/api/admin/documents",
            headers=admin_headers,
            data={"document_type": "examination", "version": "live-almanac-test-1"},
            files={"file": (pdf_path.name, pdf_file, "application/pdf")},
        )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    assert uploaded.json()["page_count"] == 2
    assert uploaded.json()["status"] == "processed"

    published = client.post(
        f"/api/admin/documents/{document_id}/publish",
        headers=admin_headers,
    )
    assert published.status_code == 200, published.text
    activated = client.post(
        f"/api/admin/documents/{document_id}/toggle",
        headers=admin_headers,
    )
    assert activated.status_code == 200, activated.text

    expected_questions = [
        ("When does Semester II end?", 17, "September", 2),
        ("What is the last date of M.Ed. Semester I?", 24, "March", 1),
        ("When do Semester I examinations begin?", 25, "March", 1),
        ("When is the Sankranthi vacation?", 12, "January", 1),
        ("What is the duration of the Semester II summer vacation?", 1, "May", 2),
    ]
    for question, day, month, page in expected_questions:
        response = client.post(
            "/api/admin/rag-test",
            headers=admin_headers,
            json={"question": question},
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["workflow"] == "university_rag"
        assert result["abstained"] is False, f"{question}: {result['answer']}"
        _assert_date_answer(result["answer"], day, month)
        if question.startswith("What is the duration"):
            assert re.search(r"\b31\b", result["answer"]), result["answer"]
        assert result["citations"]
        citation = result["citations"][0]
        assert citation["document_id"] == document_id
        assert citation["page_number"] == page
        with SessionLocal() as db:
            evidence = db.get(Evidence, citation["evidence_id"])
            document = db.get(Document, document_id)
            assert evidence is not None
            assert document is not None
            assert citation["text"] == evidence.text
            assert evidence.document_id == document.id

    fee_response = client.post(
        "/api/admin/rag-test",
        headers=admin_headers,
        json={"question": "What is the official MGU MBA examination fee?"},
    )
    assert fee_response.status_code == 200, fee_response.text
    assert fee_response.json()["answer"] == ABSTENTION
    assert fee_response.json()["citations"] == []

    user_headers = {"Authorization": f"Bearer {normal_account['access_token']}"}
    for question, day, month, page in expected_questions:
        user_rag = client.post(
            "/api/chat",
            headers=user_headers,
            json={"question": question},
        )
        assert user_rag.status_code == 200, user_rag.text
        user_rag_result = user_rag.json()
        assert user_rag_result["workflow"] == "university_rag"
        assert user_rag_result["abstained"] is False, f"{question}: {user_rag_result['answer']}"
        _assert_date_answer(user_rag_result["answer"], day, month)
        if question.startswith("What is the duration"):
            assert re.search(r"\b31\b", user_rag_result["answer"]), user_rag_result["answer"]
        citation = user_rag_result["citations"][0]
        assert citation["document_id"] == document_id
        assert citation["page_number"] == page
        with SessionLocal() as db:
            evidence = db.get(Evidence, citation["evidence_id"])
            assert evidence is not None
            assert citation["text"] == evidence.text

    deactivated = client.post(
        f"/api/admin/documents/{document_id}/toggle",
        headers=admin_headers,
    )
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["active"] is False
    for endpoint, headers in (
        ("/api/admin/rag-test", admin_headers),
        ("/api/chat", user_headers),
    ):
        response = client.post(
            endpoint,
            headers=headers,
            json={"question": "When does Semester II end?"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["answer"] == ABSTENTION
        assert response.json()["citations"] == []

    for question in (
        "Hello, how are you?",
        "Explain artificial intelligence.",
        "What is Python?",
    ):
        response = client.post(
            "/api/chat",
            headers=user_headers,
            json={"question": question},
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["workflow"] == "general_conversation"
        assert result["abstained"] is False
        assert result["answer"].strip()
        assert result["answer"] != ABSTENTION
        assert result["citations"] == []
