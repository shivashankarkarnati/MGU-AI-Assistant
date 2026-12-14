import asyncio
import os
import re

import pytest

from app.llama_generation import generate_knowledge_answer


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_MULTILINGUAL_TESTS", "").strip().lower() != "true",
    reason="Set RUN_LIVE_MULTILINGUAL_TESTS=true to use the local Ollama model",
)


def test_live_telugu_and_hindi_answers_use_requested_scripts():
    telugu = asyncio.run(generate_knowledge_answer(
        "Explain Python in simple Telugu.",
        language={"code": "telugu", "label": "Telugu", "style": "telugu"},
    ))
    hindi = asyncio.run(generate_knowledge_answer(
        "Explain Python in simple Hindi.",
        language={"code": "hindi", "label": "Hindi", "style": "hindi"},
    ))

    assert re.search(r"[\u0c00-\u0c7f]", telugu)
    assert re.search(r"[\u0900-\u097f]", hindi)
    assert "Python" in telugu
    assert "Python" in hindi


def test_live_tanglish_answer_uses_latin_letters():
    tanglish = asyncio.run(generate_knowledge_answer(
        "Python ante enti?",
        language={"code": "telugu", "label": "Tanglish", "style": "tanglish"},
    ))

    assert re.search(r"\b(?:ante|enti|python)\b", tanglish.casefold())
    assert not re.search(r"[\u0c00-\u0c7f]", tanglish)
