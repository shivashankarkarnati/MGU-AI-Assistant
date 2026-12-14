import re


STOP_WORDS = {
    "a", "about", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "me", "of", "on", "or", "please",
    "the", "this", "to", "what", "when", "where", "which", "who", "why", "with",
}

UNIVERSITY_OFFICIAL_RE = re.compile(
    r"\b(?:semester|exam(?:ination)?s?|examination date|academic calendar|academic year|"
    r"fee|fees|tuition|admission deadline|admissions?|eligibility|affiliation|circular|"
    r"notification|regulation|ordinance|hall ticket|syllabus|scholarship|attendance|"
    r"cutoff|holiday|vacation|official policy)\b",
    re.I,
)
UNIVERSITY_PROFILE_RE = re.compile(
    r"\b(?:tell me about|history|colleges?|departments?|facilities|campus|courses?|"
    r"programmes?|programs?|profile|overview)\b",
    re.I,
)
CONVERSATION_REQUEST_RE = re.compile(
    r"\b(?:explain|describe|define|tell|write|joke|teach|help)\b",
    re.I,
)
SEMESTER_RE = re.compile(r"\b(?:semester|sem)\s*[-:]?\s*(iii|ii|i|[1-9])\b", re.I)
CURRENT_OR_RESEARCH_RE = re.compile(
    r"\b(?:latest|current|today|now|recent|up.?to.?date|research|references?|"
    r"verify|verification|sources?|cite|citations?|compare|comparison|news|trends?)\b",
    re.I,
)
GENERAL_KNOWLEDGE_RE = re.compile(
    r"\b(?:explain|define|describe|what is|what are|how does|how do|"
    r"difference between|compare|teach me|python|artificial intelligence|machine learning|"
    r"programming|algorithm|framework|technology|science|mathematics|history of)\b",
    re.I,
)
CASUAL_CONVERSATION_RE = re.compile(
    r"\b(?:hi|hello|hey|bro|buddy|thanks?|thank you|how are you|how's it going|"
    r"good (?:morning|afternoon|evening)|joke|funny|nice to meet you)\b",
    re.I,
)
FOLLOW_UP_RE = re.compile(
    r"\b(?:this|that|it|these|those|there|here|them|they|also|another|more|"
    r"what about|how about|can you explain|tell me more)\b",
    re.I,
)
TELUGU_RE = re.compile(r"[\u0c00-\u0c7f]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
TANGLISH_TERMS = {
    "ante", "enti", "ela", "avtundi", "avtundhi", "avuthundi", "cheppu", "chappu",
    "undi", "ledu", "kavali", "gurinchi", "telugu", "nenu", "meeru", "chala",
    "bagundi", "enduku", "ekkada", "emiti", "emiti?", "vuntundi", "vundhi",
}
HINGLISH_TERMS = {
    "kya", "hai", "hain", "kaise", "batao", "bataye", "samjhao", "mujhe",
    "aap", "aur", "mein", "nahin", "nahi", "achha", "acha", "chalo",
}


def route_question(question: str, conversation_context: str = "") -> str:
    lowered = question.casefold().strip()
    normalized = re.sub(r"[^a-z0-9\s']", " ", lowered)
    normalized = " ".join(normalized.split())

    if not normalized:
        return "clarification"
    has_university_profile = bool(UNIVERSITY_PROFILE_RE.search(lowered))
    has_university_official = bool(UNIVERSITY_OFFICIAL_RE.search(lowered))
    has_general_knowledge = bool(GENERAL_KNOWLEDGE_RE.search(lowered))
    has_current_research = bool(CURRENT_OR_RESEARCH_RE.search(lowered))
    has_mgu_reference = bool(re.search(r"\b(?:mgu|mahatma gandhi university|university)\b", lowered))

    if CASUAL_CONVERSATION_RE.search(lowered) and not has_general_knowledge:
        return "general_conversation"
    if (
        has_university_profile
        or (has_mgu_reference and has_current_research)
    ) and has_general_knowledge:
        return "mixed_query"
    if has_university_official:
        if has_current_research:
            return "mixed_query"
        return "university_rag"
    if has_university_profile and not has_university_official:
        return "hybrid_university"
    if has_mgu_reference and has_current_research:
        return "hybrid_university"
    if has_current_research and (
        has_general_knowledge or re.search(r"\b(?:latest|recent|current|research|compare)\b", lowered)
    ):
        return "web_research"
    if FOLLOW_UP_RE.search(lowered) and not conversation_context:
        return "clarification"
    if FOLLOW_UP_RE.search(lowered) and conversation_context:
        context_lower = conversation_context.casefold()
        if re.search(r"\bmgu\b|\bmahatma gandhi university\b", context_lower):
            return "hybrid_university"
        if re.search(r"\b(?:python|artificial intelligence|machine learning|programming|algorithm)\b", context_lower):
            return "general_knowledge"
        return "general_conversation"
    if len(normalized.split()) <= 1:
        return "clarification"
    if has_general_knowledge:
        return "general_knowledge"
    if CONVERSATION_REQUEST_RE.search(normalized):
        return "general_conversation"
    return "general_knowledge"


def detect_language(question: str) -> dict:
    lowered = question.casefold()
    if re.search(r"\b(?:in|using)\s+(?:simple\s+)?tanglish\b", lowered):
        return {"code": "telugu", "label": "Tanglish", "style": "tanglish"}
    if re.search(r"\b(?:in|using)\s+(?:simple\s+)?hinglish\b", lowered):
        return {"code": "hindi", "label": "Hinglish", "style": "hinglish"}
    if re.search(r"\b(?:in|using)\s+(?:simple\s+)?telugu\b", lowered):
        return {"code": "telugu", "label": "Telugu", "style": "telugu"}
    if re.search(r"\b(?:in|using)\s+(?:simple\s+)?hindi\b", lowered):
        return {"code": "hindi", "label": "Hindi", "style": "hindi"}
    if re.search(r"\b(?:in|using)\s+(?:simple\s+)?english\b", lowered):
        return {"code": "english", "label": "English", "style": "english"}
    if TELUGU_RE.search(question):
        return {"code": "telugu", "label": "Telugu", "style": "telugu"}
    if DEVANAGARI_RE.search(question):
        return {"code": "hindi", "label": "Hindi", "style": "hindi"}

    tokens = set(re.findall(r"[a-z]+", question.casefold()))
    tanglish = tokens & TANGLISH_TERMS
    hinglish = tokens & HINGLISH_TERMS
    if tanglish and hinglish:
        return {"code": "other", "label": "Mixed transliteration", "style": "mixed_transliterated"}
    if tanglish:
        return {"code": "telugu", "label": "Tanglish", "style": "tanglish"}
    if hinglish:
        return {"code": "hindi", "label": "Hinglish", "style": "hinglish"}
    if re.search(r"[\u0600-\u06ff]", question):
        return {"code": "other", "label": "Arabic", "style": "same_language"}
    if re.search(r"[\u4e00-\u9fff]", question):
        return {"code": "other", "label": "Chinese", "style": "same_language"}
    if re.search(r"[\u3040-\u30ff]", question):
        return {"code": "other", "label": "Japanese", "style": "same_language"}
    if re.search(r"[\uac00-\ud7af]", question):
        return {"code": "other", "label": "Korean", "style": "same_language"}
    return {"code": "english", "label": "English", "style": "english"}


def resolve_response_language(requested: str, question: str) -> dict:
    if requested == "telugu":
        return {"code": "telugu", "label": "Telugu", "style": "telugu"}
    if requested == "hindi":
        return {"code": "hindi", "label": "Hindi", "style": "hindi"}
    if requested == "english":
        return {"code": "english", "label": "English", "style": "english"}
    return detect_language(question)


def process_query(question: str) -> dict:
    tokens = re.findall(r"[a-z0-9]+", question.casefold())
    concepts = [token for token in tokens if token not in STOP_WORDS]
    normalized = " ".join(concepts) or question.strip().casefold()
    lowered = question.casefold()
    semester_match = SEMESTER_RE.search(lowered)
    semester_number = None
    if semester_match:
        semester = semester_match.group(1).lower()
        semester_number = int(semester) if semester.isdigit() else len(semester)

    if any(term in lowered for term in ("summarize", "summarise", "summary")):
        intent = "summarization"
    elif any(term in lowered for term in ("compare", "difference", "versus", " vs ")):
        intent = "comparison"
    elif re.search(
        r"\b(?:when|date|deadline|calendar|duration|last day|how long|ends?|begins?|starts?)\b",
        lowered,
    ):
        intent = "date_lookup"
    else:
        intent = "factual_lookup"
    return {
        "original": question,
        "normalized": normalized,
        "terms": concepts,
        "intent": intent,
        "semester_number": semester_number,
    }
