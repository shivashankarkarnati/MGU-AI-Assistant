import os
import re

import httpx

from .nlp_query import process_query


OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "")
SEMESTER_END_DATE_QUESTION_RE = re.compile(
    r"\b(?:last\s+(?:day|date)|end(?:s|ing)?(?:\s+date)?|finish(?:es|ing)?)\b.*\bsemester\b"
    r"|\bsemester\b.*\b(?:last\s+(?:day|date)|end(?:s|ing)?|finish(?:es|ing)?)\b",
    re.IGNORECASE,
)


class LLMUnavailableError(RuntimeError):
    pass


def _source_description(source: dict) -> str:
    source_type = source.get("source_type", "internal_document")
    if source_type in {"official_website", "external_reference"}:
        details = [source.get("source_label", "External Reference"), source["document_name"]]
        if source.get("url"):
            details.append(source["url"])
        if source.get("retrieved_at"):
            details.append(f"retrieved {source['retrieved_at']}")
        if source.get("page_number"):
            details.append(f"page {source['page_number']}")
        if source.get("heading") or source.get("section"):
            details.append(source.get("heading") or source.get("section"))
        return f"[{source['source_number']}] " + " - ".join(details)

    return (
        f"[{source['source_number']}] {source['document_name']} "
        f"v{source['document_version']}, page {source['page_number'] or 'not recorded'}, "
        f"{source['heading'] or source['section'] or 'section not recorded'}"
    )


async def _generate(prompt: str, temperature: float, num_predict: int = 512) -> str:
    """Generate with the configured Ollama model through LangChain."""
    try:
        from langchain_ollama import ChatOllama

        client_kwargs = {"timeout": 90}

        if OLLAMA_API_KEY:
            client_kwargs["headers"] = {
                "Authorization": f"Bearer {OLLAMA_API_KEY}"
            }

        model = ChatOllama(
            model=OLLAMA_MODEL,
            base_url=OLLAMA_URL,
            temperature=temperature,
            num_predict=num_predict,
            client_kwargs=client_kwargs,
        )

        result = await model.ainvoke(prompt)
        answer = result.content
    except ImportError as exc:
        raise LLMUnavailableError(
            "LangChain Ollama integration is not installed. Install backend requirements."
        ) from exc
    except Exception as exc:
        raise LLMUnavailableError(
            f"Ollama model '{OLLAMA_MODEL}' is unavailable at {OLLAMA_URL}. "
            "Check that Ollama is running and the model has been pulled."
        ) from exc

    if isinstance(answer, list):
        answer = "".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in answer
        )
    if not isinstance(answer, str) or not answer.strip():
        raise LLMUnavailableError("Ollama returned an empty or unsupported response.")
    return answer.strip()


def _language_instruction(language: dict) -> str:
    code = language.get("code", "english")
    style = language.get("style", "english")
    if code == "telugu":
        if style == "tanglish":
            return (
                "Respond in Tanglish: Telugu ideas written with English letters, while preserving "
                "technical terms such as Python, FastAPI, React, API, RAG, and SQL. Use Telugu "
                "vocabulary and sentence patterns such as 'ante', 'enti', 'ela', 'avuthundi', and "
                "'cheppu'; write every Telugu word using Latin letters only and do not use Telugu "
                "script, Hindi, or Hinglish."
            )
        return (
            "Respond in natural Telugu using the Telugu script, while preserving technical terms "
            "such as Python, FastAPI, React, API, RAG, and SQL. Keep the exact Latin spelling of "
            "every technical term; do not transliterate them."
        )
    if code == "hindi":
        if style == "hinglish":
            return (
                "Respond in Hinglish: Hindi ideas written with English letters, while preserving "
                "technical terms such as Python, FastAPI, React, API, RAG, and SQL."
            )
        return (
            "Respond in natural Hindi using the Devanagari script, while preserving technical terms "
            "such as Python, FastAPI, React, API, RAG, and SQL. Keep the exact Latin spelling of "
            "every technical term; do not transliterate them."
        )
    if code == "other":
        return (
            "Respond in the same language and writing script as the user's latest message, while "
            "preserving technical terms such as Python, FastAPI, React, API, RAG, and SQL."
        )
    return (
        "Respond in clear natural English, while preserving technical terms such as Python, "
        "FastAPI, React, API, RAG, and SQL."
    )


def _conversation_history_prompt(history: str, language: dict) -> str:
    instruction = f"{_language_instruction(language)} "
    if not history:
        return instruction
    return (
        instruction
        + "Use the conversation below only to understand references and maintain continuity. "
        "Do not repeat information unnecessarily.\n\n"
        f"{history}\n\n"
    )


async def generate_conversational_answer(
    question: str,
    history: str = "",
    language: dict | None = None,
) -> str:
    language = language or {"code": "english", "label": "English", "style": "english"}
    prompt = (
        "You are a helpful conversational assistant. Respond naturally, clearly, and directly to the "
        "user's greeting or casual message. Keep the response concise unless the user asks for detail. "
        "Do not claim that a response is an official Mahatma Gandhi University statement, and do not "
        "invent MGU regulations, dates, fees, notices, or other university-specific facts.\n\n"
        f"{_conversation_history_prompt(history, language)}"
        f"User: {question}\nAssistant:"
    )
    return await _generate(prompt, temperature=0.7)


async def generate_knowledge_answer(
    question: str,
    history: str = "",
    language: dict | None = None,
) -> str:
    language = language or {"code": "english", "label": "English", "style": "english"}
    prompt = (
        "You are a knowledgeable, natural assistant. Answer the user's educational or technical "
        "question directly and clearly. Use examples, headings, or lists when they improve understanding. "
        "Give a useful level of detail without padding. Distinguish established information from "
        "uncertain details, and do not present general knowledge as an official MGU policy. "
        "If the question asks for current facts, verification, research, or references, say that "
        "current sources are needed rather than inventing them.\n\n"
        f"{_conversation_history_prompt(history, language)}"
        f"User: {question}\nAssistant:"
    )
    return await _generate(prompt, temperature=0.45)


async def generate_research_answer(
    question: str,
    sources: list[dict],
    history: str = "",
    language: dict | None = None,
) -> str:
    language = language or {"code": "english", "label": "English", "style": "english"}
    source_list = "\n".join(_source_description(source) for source in sources)
    evidence = "\n\n".join(
        f"[Source {source['source_number']}: {source['source_label']} - "
        f"{source['document_name']} ({source['url']}); retrieved {source['retrieved_at']}]\n"
        f"{source['text']}"
        for source in sources
    )
    prompt = (
        "You are a research-oriented assistant. Answer from the fetched source text below. "
        "Compare the sources, prioritize authoritative and recent information, and clearly identify "
        "disagreements or uncertainty. Cite every factual claim with the exact source marker, such as "
        "[1]. Do not infer source metadata or URLs, and do not use knowledge outside the supplied "
        "source text to fill gaps. If the sources do not establish an answer, say so explicitly.\n\n"
        f"{_conversation_history_prompt(history, language)}"
        f"Sources:\n{source_list}\n\nEvidence:\n{evidence}\n\n"
        f"Question: {question}\nAnswer:"
    )
    return await _generate(prompt, temperature=0.2)


async def generate_answer(
    question: str,
    context: str,
    sources: list[dict],
    conflicts: list[dict],
    allow_general_knowledge: bool = False,
    language: dict | None = None,
) -> str:
    language = language or {"code": "english", "label": "English", "style": "english"}
    has_external_sources = any(
        source.get("source_type") in {"official_website", "external_reference"}
        for source in sources
    )
    if process_query(question)["intent"] == "date_lookup":
        date_source_policy = (
            "The listed web source content was fetched from the URL shown; search-result snippets "
            "are not evidence. Prefer current MGU Official Website content for current university facts. "
            if has_external_sources else ""
        )
        date_sources = "\n\n".join(
            f"{_source_description(source)}\nEvidence: {source['text']}"
            for source in sources
        )
        semester_end_instruction = (
            " This question asks for the last day of a semester; use only the date explicitly "
            "attached to 'Last day of Semester'."
            if SEMESTER_END_DATE_QUESTION_RE.search(question) else ""
        )
        conflict_instruction = (
            " The evidence conflicts; identify the conflict and cite the sources."
            if conflicts else ""
        )
        prompt = (
            "Answer only from the evidence below. The section heading is part of the evidence and "
            "applies to its table row. An 'X onwards' date is the start date of the named event. "
            "Do not infer other facts. If the requested fact is supported, answer with the date and "
            "cite the source marker. If unsupported, say: "
            "'The available published MGU documents do not establish this answer.'"
            f"{_language_instruction(language)} "
            f"{date_source_policy}{semester_end_instruction}{conflict_instruction}\n\n"
            f"{date_sources}\n\nQuestion: {question}\nAnswer:"
        )
        return await _generate(prompt, temperature=0.1)

    source_list = "\n".join(_source_description(source) for source in sources)
    conflict_instruction = (
        "The evidence contains potential conflicts. State that the sources conflict, cite each source, "
        "and do not silently select one."
        if conflicts else
        "If the supplied evidence does not establish an answer, say that explicitly."
    )
    semester_end_instruction = (
        "This question asks for the last day of a semester. Use only a date explicitly attached to "
        "'Last day of Semester'; do not infer a month-end date or substitute an examination date."
        if SEMESTER_END_DATE_QUESTION_RE.search(question) else ""
    )
    evidence_policy = (
        "Use only the supplied published MGU document evidence and the fetched page text for the "
        "listed web sources; search snippets and titles are not evidence. Prefer current MGU Official "
        "Website material for current university facts, and distinguish it from External References. "
        "If sources disagree and the disagreement cannot be resolved from their dates and authority, "
        "describe the disagreement rather than combining the claims. "
        if has_external_sources else
        "Use only the supplied published MGU document evidence. "
    )
    mixed_policy = (
        "For the non-university portion of a mixed question, use established general knowledge "
        "and clearly distinguish it from cited university claims. Never use general knowledge to "
        "fill an official MGU fact, date, fee, regulation, or policy gap. "
        if allow_general_knowledge else ""
    )
    prompt = (
        "You are the MGU University Knowledge Assistant. "
        f"{_language_instruction(language)} "
        f"{evidence_policy}"
        f"{mixed_policy}"
        "Do not fill gaps from prior knowledge or invent facts. Section headings and parent headings "
        "apply to the rows or entries beneath them and may be used to interpret their scope. A date "
        "followed by 'onwards' is the start date of the named event. When the requested fact is "
        "supported by the evidence and its structure, answer it directly rather than abstaining. Cite "
        "every factual sentence with the exact source marker, such as [1]; do not use document titles or "
        "page numbers instead of markers. Include a year only when the evidence provides it. If evidence "
        "is insufficient, state: 'The available published MGU documents do not establish this answer.' "
        f"{semester_end_instruction} {conflict_instruction}\n\n"
        f"Sources:\n{source_list}\n\n"
        f"Evidence:\n{context}\n\n"
        f"Question: {question}\nAnswer:"
    )
    return await _generate(prompt, temperature=0.1)


async def normalize_retrieval_query(question: str, language: dict) -> str:
    if language.get("code") == "english":
        return question
    prompt = (
        "Rewrite the user's search query as a concise English query for retrieving English "
        "documents. Preserve named entities, technical terms, and the requested subject. "
        "Do not answer the question. Return only the rewritten query.\n\n"
        f"User query: {question}\nEnglish retrieval query:"
    )
    normalized = await _generate(prompt, temperature=0.0, num_predict=96)
    return normalized.strip().strip("\"'") or question


async def generate_context_summary(existing_summary: str, messages: list[dict]) -> str:
    history = "\n".join(
        f"{message['role']}: {message['content']}"
        for message in messages
    )
    prompt = (
        "Create a compact conversation summary for future follow-up questions. Preserve important "
        "user instructions, decisions, entities, unresolved topics, and the latest factual details. "
        "Do not invent facts. Omit filler and repeated wording. Return plain text in a concise "
        "bullet-style summary.\n\n"
        f"Existing summary:\n{existing_summary or 'None'}\n\n"
        f"Messages to incorporate:\n{history}\n\nSummary:"
    )
    summary = await _generate(prompt, temperature=0.1, num_predict=320)
    if not summary.strip():
        raise LLMUnavailableError("Ollama returned an empty conversation summary")
    return summary.strip()
