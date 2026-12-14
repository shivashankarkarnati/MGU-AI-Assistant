import httpx
import pytest

from app.llama_generation import OLLAMA_MODEL, OLLAMA_URL
from app.main import SessionLocal
from app.models import Document, Evidence


def test_real_ollama_answer_cites_retrieved_database_evidence(
    client, admin_headers, normal_account,
):
    try:
        tags_response = httpx.get(f"{OLLAMA_URL.rstrip('/')}/api/tags", timeout=3)
        tags_response.raise_for_status()
        available_models = {model["name"].split(":")[0] for model in tags_response.json()["models"]}
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pytest.skip("Ollama is unavailable; live generation requires the configured local model")

    if OLLAMA_MODEL.split(":")[0] not in available_models:
        pytest.skip(f"The configured Ollama model {OLLAMA_MODEL!r} is not installed")

    test_evidence = (
        "TEST FIXTURE ONLY - not official MGU policy.\n"
        "SECTION 1 Attendance threshold\n"
        "For this isolated integration test, the attendance threshold is exactly 75 percent."
    )
    uploaded = client.post(
        "/api/admin/documents",
        headers=admin_headers,
        data={"document_type": "other", "version": "live-test-1"},
        files={"file": ("Temporary live RAG test fixture.txt", test_evidence, "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]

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

    user_headers = {"Authorization": f"Bearer {normal_account['access_token']}"}
    chat_response = client.post(
        "/api/chat",
        headers=user_headers,
        json={"question": "According to the test fixture, what is the attendance threshold?"},
    )
    assert chat_response.status_code == 200, chat_response.text
    result = chat_response.json()
    assert result["answer"]
    assert "75" in result["answer"]
    assert result["abstained"] is False
    assert result["citations"]

    citation = result["citations"][0]
    with SessionLocal() as db:
        evidence = db.get(Evidence, citation["evidence_id"])
        document = db.get(Document, citation["document_id"])
        assert evidence is not None
        assert document is not None
        assert evidence.document_id == document.id
        assert citation["document_id"] == document_id
        assert citation["text"] == evidence.text
        assert citation["page_number"] == evidence.page_number == 1
        assert document.active and document.published and document.is_current
