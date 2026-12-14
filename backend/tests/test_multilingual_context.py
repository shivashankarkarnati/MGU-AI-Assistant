import asyncio
import json

import pytest
from sqlalchemy import func, select

from app import llama_generation, main
from app.llama_generation import LLMUnavailableError
from app.main import SessionLocal
from app.models import Conversation, Message
from app.nlp_query import detect_language, resolve_response_language
from app.web_search import WebSearchOutcome


@pytest.mark.parametrize(
    ("question", "code", "style"),
    [
        ("Python ante enti?", "telugu", "tanglish"),
        ("Python kya hai?", "hindi", "hinglish"),
        ("Python ante enti? Explain in English.", "english", "english"),
        ("Explain that example in Telugu.", "telugu", "telugu"),
        ("Explain that example in Hindi.", "hindi", "hindi"),
        ("Python क्या है?", "hindi", "hindi"),
        ("Python అంటే ఏమిటి?", "telugu", "telugu"),
        ("Explain Python.", "english", "english"),
    ],
)
def test_automatic_language_detection(question, code, style):
    detected = detect_language(question)
    assert detected["code"] == code
    assert detected["style"] == style


def test_manual_language_selection_overrides_detection():
    assert resolve_response_language("hindi", "Python ante enti?")["code"] == "hindi"
    assert resolve_response_language("english", "Python क्या है?")["code"] == "english"
    assert resolve_response_language("telugu", "Explain Python.")["code"] == "telugu"


def test_multilingual_prompt_preserves_technical_terms(monkeypatch):
    prompts = []

    async def capture(prompt, temperature, num_predict=512):
        prompts.append(prompt)
        return "Python అనేది..."

    monkeypatch.setattr(llama_generation, "_generate", capture)
    asyncio.run(llama_generation.generate_knowledge_answer(
        "Python ante enti?",
        language={"code": "telugu", "label": "Tanglish", "style": "tanglish"},
    ))

    assert "Tanglish" in prompts[0]
    assert "Python, FastAPI, React, API, RAG, and SQL" in prompts[0]


def test_multilingual_query_is_normalized_for_english_embeddings(monkeypatch):
    async def capture(prompt, temperature, num_predict=512):
        assert "English retrieval query" in prompt
        assert "Python ante enti" in prompt
        return "What is Python?"

    monkeypatch.setattr(llama_generation, "_generate", capture)
    normalized = asyncio.run(llama_generation.normalize_retrieval_query(
        "Python ante enti?",
        {"code": "telugu", "label": "Tanglish", "style": "tanglish"},
    ))
    assert normalized == "What is Python?"


def test_stream_returns_detected_language_and_manual_language(
    client,
    normal_account,
    monkeypatch,
):
    async def fake_knowledge(question, history="", language=None):
        assert language["style"] == "tanglish"
        return "Python అనేది..."

    monkeypatch.setattr(main, "generate_knowledge_answer", fake_knowledge)
    response = client.post(
        "/api/chat/stream",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Python ante enti?", "response_language": "auto"},
    )
    assert response.status_code == 200
    assert '"response_language": "telugu"' in response.text
    assert '"response_language_label": "Tanglish"' in response.text
    result = [
        json.loads(line[6:])
        for line in response.text.split("\n\n")
        if line.startswith("data: ")
    ][-1]
    reload = client.get(
        f"/api/conversations/{result['conversation_id']}",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
    )
    assert reload.json()["messages"][1]["response_language_label"] == "Tanglish"

    async def fake_manual(question, history="", language=None):
        assert language["code"] == "hindi"
        return "Python एक..."

    monkeypatch.setattr(main, "generate_knowledge_answer", fake_manual)
    response = client.post(
        "/api/chat/stream",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Explain Python.", "response_language": "hindi"},
    )
    assert '"response_language": "hindi"' in response.text


def test_retrieval_normalization_failure_is_reported(client, normal_account, monkeypatch):
    async def failed_normalization(question, language):
        raise LLMUnavailableError("normalization unavailable")

    monkeypatch.setattr(main, "normalize_retrieval_query", failed_normalization)
    async def failed_search(question, start_number=1):
        return WebSearchOutcome([], "not_configured")

    monkeypatch.setattr(main, "search_university_web", failed_search)
    response = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {normal_account['access_token']}"},
        json={"question": "Tell me about MGU in Telugu.", "response_language": "auto"},
    )

    assert response.status_code == 200
    assert response.json()["retrieval_query_warning"] == (
        "Multilingual query normalization was unavailable; using the original query."
    )


def test_long_conversation_summary_is_persisted_and_reloaded(
    client,
    normal_account,
    monkeypatch,
):
    headers = {"Authorization": f"Bearer {normal_account['access_token']}"}
    async def fake_knowledge(question, history="", language=None):
        return "Python is a programming language."

    monkeypatch.setattr(main, "generate_knowledge_answer", fake_knowledge)
    conversation = client.post(
        "/api/chat",
        headers=headers,
        json={"question": "Explain Python.", "response_language": "english"},
    )
    conversation_id = conversation.json()["conversation_id"]

    async def fake_summary(existing_summary, messages):
        assert messages
        return "Python was discussed. A simple example was requested."

    monkeypatch.setattr(main, "generate_context_summary", fake_summary)
    monkeypatch.setattr(main, "CONTEXT_TOKEN_BUDGET", 20)
    monkeypatch.setattr(main, "RECENT_CONTEXT_MESSAGES", 4)

    with SessionLocal() as db:
        row = db.get(Conversation, conversation_id)
        for index in range(12):
            db.add(Message(
                conversation_id=conversation_id,
                role="user" if index % 2 == 0 else "assistant",
                content=f"Long conversation message {index} with details.",
            ))
        db.commit()

        context, warning = asyncio.run(main._conversation_history(db, row))
        assert warning == ""
        assert "Python was discussed" in context
        assert row.summary_through_message_id
        summary_through = row.summary_through_message_id

        db.expire_all()
        reloaded = db.get(Conversation, conversation_id)
        assert reloaded.context_summary == "Python was discussed. A simple example was requested."
        assert reloaded.summary_through_message_id == summary_through


def test_summarization_failure_keeps_messages_and_uses_recent_context(
    client,
    normal_account,
    monkeypatch,
):
    headers = {"Authorization": f"Bearer {normal_account['access_token']}"}
    async def fake_knowledge(question, history="", language=None):
        return "Python is a programming language."

    monkeypatch.setattr(main, "generate_knowledge_answer", fake_knowledge)
    conversation = client.post(
        "/api/chat",
        headers=headers,
        json={"question": "Explain Python.", "response_language": "english"},
    )
    conversation_id = conversation.json()["conversation_id"]

    async def failed_summary(existing_summary, messages):
        raise LLMUnavailableError("summary unavailable")

    monkeypatch.setattr(main, "generate_context_summary", failed_summary)
    monkeypatch.setattr(main, "CONTEXT_TOKEN_BUDGET", 20)
    monkeypatch.setattr(main, "RECENT_CONTEXT_MESSAGES", 4)

    with SessionLocal() as db:
        row = db.get(Conversation, conversation_id)
        for index in range(12):
            db.add(Message(
                conversation_id=conversation_id,
                role="user" if index % 2 == 0 else "assistant",
                content=f"Preserved message {index}.",
            ))
        db.commit()

        context, warning = asyncio.run(main._conversation_history(db, row))
        assert "Preserved message" in context
        assert "summarization was unavailable" in warning
        assert row.context_summary is None
        assert db.scalar(
            select(func.count(Message.id))
            .where(Message.conversation_id == conversation_id)
        ) == 14
