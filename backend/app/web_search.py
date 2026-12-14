import asyncio
import hashlib
import ipaddress
import json
import math
import os
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import httpx


TAVILY_SEARCH_URL = "https://api.tavily.com/search"
DEFAULT_OFFICIAL_DOMAINS = ("mguniversity.ac.in",)
DEFAULT_AUTHORITATIVE_DOMAINS = (
    "ugc.gov.in",
    "naac.gov.in",
    "nirfindia.org",
    "telangana.gov.in",
)
MAX_PAGE_CHARS = 14000
MAX_RESULTS = 5
MAX_PROVIDER_RESPONSE_BYTES = 2 * 1024 * 1024
MIN_SEARCH_INTERVAL_SECONDS = 1.0
QUERY_STOP_WORDS = {
    "about", "available", "does", "give", "information", "me", "of", "tell",
    "the", "what", "which", "who", "with",
}

_RATE_LOCK = threading.Lock()
_NEXT_SEARCH_AT = 0.0


@dataclass(frozen=True)
class WebSearchOutcome:
    sources: list[dict]
    status: str


def _domains_from_env(name: str, defaults: tuple[str, ...]) -> tuple[str, ...]:
    configured = os.getenv(name, "")
    values = configured.split(",") if configured.strip() else defaults
    domains = tuple(
        domain.strip().casefold().lstrip(".")
        for domain in values
        if domain.strip()
    )
    return domains or defaults


def _allowed_domain(host: str, domains: tuple[str, ...]) -> bool:
    normalized_host = host.casefold().rstrip(".")
    return any(
        normalized_host == domain or normalized_host.endswith(f".{domain}")
        for domain in domains
    )


def _validate_public_url(url: str, allowed_domains: tuple[str, ...]) -> str:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("invalid_url") from exc

    if (
        parsed.scheme.casefold() != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or (port is not None and port != 443)
        or not _allowed_domain(host, allowed_domains)
    ):
        raise ValueError("unapproved_url")

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("non_public_url")

    return urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))


async def _throttle_search() -> None:
    global _NEXT_SEARCH_AT
    now = time.monotonic()
    with _RATE_LOCK:
        scheduled = max(now, _NEXT_SEARCH_AT)
        _NEXT_SEARCH_AT = scheduled + MIN_SEARCH_INTERVAL_SECONDS
    await asyncio.sleep(max(0.0, scheduled - now))


async def _tavily_search(
    question: str,
    api_key: str,
    timeout: float,
    count: int,
    allowed_domains: tuple[str, ...] | None,
) -> list[dict]:
    request_payload = {
        "query": question,
        "topic": "general",
        "search_depth": "basic",
        "max_results": count,
        "include_answer": False,
        "include_raw_content": "text",
        "country": "india",
        "language": "en",
        "safe_search": True,
    }
    if allowed_domains:
        request_payload["include_domains"] = list(allowed_domains)
        request_payload["include_domains_mode"] = "restrict"
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST",
            TAVILY_SEARCH_URL,
            json=request_payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        ) as response:
            response.raise_for_status()
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > MAX_PROVIDER_RESPONSE_BYTES:
                    raise ValueError("provider_response_too_large")
                body.extend(chunk)
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("invalid_search_response")
    results = payload.get("results", [])
    if not isinstance(results, list):
        raise ValueError("invalid_search_response")
    return [result for result in results if isinstance(result, dict)]


def _query_terms(question: str) -> set[str]:
    terms = {
        token
        for token in re.findall(r"[a-z0-9]{3,}", question.casefold())
        if token not in QUERY_STOP_WORDS
    }
    if "mgu" in terms:
        terms.add("university")
    return terms


def _relevant_excerpt(text: str, question: str) -> str:
    terms = _query_terms(question)
    sentences = [
        " ".join(part.split())
        for part in re.split(r"(?<=[.!?])\s+|\n+", text)
        if part.strip()
    ]
    if not terms:
        return " ".join(sentences)[:MAX_PAGE_CHARS]
    ranked = [
        (sum(term in set(re.findall(r"[a-z0-9]{3,}", sentence.casefold())) for term in terms), index, sentence)
        for index, sentence in enumerate(sentences)
    ]
    relevant = [(index, sentence) for score, index, sentence in ranked if score]
    if not relevant:
        return ""
    chosen = sorted(relevant, key=lambda item: (-sum(
        term in set(re.findall(r"[a-z0-9]{3,}", item[1].casefold()))
        for term in terms
    ), item[0]))[:8]
    return " ".join(sentence for _, sentence in sorted(chosen))[:MAX_PAGE_CHARS]


def _provider_score(result: dict, rank: int) -> float:
    try:
        score = float(result.get("score"))
    except (TypeError, ValueError):
        score = 1.0 / rank
    return score if 0.0 <= score <= 1.0 else 1.0 / rank


async def search_university_web(question: str, start_number: int = 1) -> WebSearchOutcome:
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        return WebSearchOutcome([], "not_configured")

    official_domains = _domains_from_env("MGU_OFFICIAL_DOMAINS", DEFAULT_OFFICIAL_DOMAINS)
    authoritative_domains = _domains_from_env(
        "MGU_AUTHORITATIVE_DOMAINS",
        DEFAULT_AUTHORITATIVE_DOMAINS,
    )
    allowed_domains = tuple(dict.fromkeys((*official_domains, *authoritative_domains)))
    try:
        timeout = float(os.getenv("WEB_SEARCH_TIMEOUT_SECONDS", "12"))
    except ValueError:
        timeout = 12.0
    if not math.isfinite(timeout):
        timeout = 12.0
    timeout = min(max(timeout, 2.0), 30.0)
    try:
        count = min(max(int(os.getenv("WEB_SEARCH_MAX_RESULTS", str(MAX_RESULTS))), 1), 8)
    except ValueError:
        count = MAX_RESULTS

    try:
        await _throttle_search()
        results = await _tavily_search(
            question,
            api_key,
            timeout,
            count,
            allowed_domains,
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            return WebSearchOutcome([], "rate_limited")
        if exc.response.status_code in {401, 403}:
            return WebSearchOutcome([], "unauthorized")
        return WebSearchOutcome([], "unavailable")
    except httpx.TimeoutException:
        return WebSearchOutcome([], "unavailable")
    except (httpx.HTTPError, ValueError, TypeError):
        return WebSearchOutcome([], "unavailable")

    candidates = []
    seen_urls = set()
    for rank, result in enumerate(results, start=1):
        raw_url = result.get("url")
        raw_content = result.get("raw_content")
        if not isinstance(raw_content, str):
            continue
        if not isinstance(raw_url, str):
            continue
        try:
            safe_url = _validate_public_url(raw_url, allowed_domains)
        except ValueError:
            continue
        if safe_url in seen_urls:
            continue
        seen_urls.add(safe_url)
        host = urlsplit(safe_url).hostname or ""
        is_official = _allowed_domain(host, official_domains)
        candidates.append((not is_official, rank, safe_url, host, is_official, result))
    candidates.sort(key=lambda item: (item[0], item[1]))
    candidates = candidates[:count]

    sources = []
    for _, rank, url, host, is_official, result in candidates:
        raw_content = result["raw_content"]
        excerpt = _relevant_excerpt(raw_content[:MAX_PROVIDER_RESPONSE_BYTES], question)
        if len(excerpt) < 80:
            continue
        title = result.get("title")
        name = title.strip() if isinstance(title, str) and title.strip() else host
        identity = hashlib.sha256(url.encode("utf-8")).hexdigest()
        sources.append({
            "source_number": start_number + len(sources),
            "source_type": "official_website" if is_official else "external_reference",
            "source_label": "MGU Official Website" if is_official else "External Reference",
            "source_name": name,
            "document_id": None,
            "document_key": f"web:{identity}",
            "document_name": name,
            "document_version": None,
            "document_type": "website",
            "page_number": None,
            "heading": None,
            "section": None,
            "subsection": None,
            "parent_section": None,
            "evidence_id": f"web-{identity[:16]}",
            "text": excerpt,
            "url": url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "relevance_score": _provider_score(result, rank),
            "confidence_score": 0.0,
            "score_components": {
                "provider_rank_score": _provider_score(result, rank),
                "official_domain": 1.0 if is_official else 0.0,
                "tavily_raw_content": 1.0,
            },
            "context_only": False,
        })
    for index, source in enumerate(sources, start=start_number):
        source["source_number"] = index
    return WebSearchOutcome(sources[:count], "ok" if sources else "no_results")


async def search_research_web(question: str, start_number: int = 1) -> WebSearchOutcome:
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        return WebSearchOutcome([], "not_configured")
    try:
        timeout = min(max(float(os.getenv("WEB_SEARCH_TIMEOUT_SECONDS", "12")), 2.0), 30.0)
    except ValueError:
        timeout = 12.0
    try:
        count = min(max(int(os.getenv("WEB_SEARCH_MAX_RESULTS", str(MAX_RESULTS))), 1), 8)
    except ValueError:
        count = MAX_RESULTS
    try:
        await _throttle_search()
        results = await _tavily_search(question, api_key, timeout, count, None)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            return WebSearchOutcome([], "rate_limited")
        if exc.response.status_code in {401, 403}:
            return WebSearchOutcome([], "unauthorized")
        return WebSearchOutcome([], "unavailable")
    except httpx.TimeoutException:
        return WebSearchOutcome([], "unavailable")
    except (httpx.HTTPError, ValueError, TypeError):
        return WebSearchOutcome([], "unavailable")

    sources = []
    seen_urls = set()
    for rank, result in enumerate(results, start=1):
        raw_url = result.get("url")
        raw_content = result.get("raw_content")
        if not isinstance(raw_url, str) or not isinstance(raw_content, str):
            continue
        try:
            parsed = urlsplit(raw_url)
            if (
                parsed.scheme.casefold() != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in {None, 443}
            ):
                continue
        except (ValueError, TypeError):
            continue
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            continue
        safe_url = urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))
        if safe_url in seen_urls:
            continue
        seen_urls.add(safe_url)
        excerpt = _relevant_excerpt(raw_content[:MAX_PROVIDER_RESPONSE_BYTES], question)
        if len(excerpt) < 60:
            continue
        host = parsed.hostname
        title = result.get("title")
        name = title.strip() if isinstance(title, str) and title.strip() else host
        identity = hashlib.sha256(safe_url.encode("utf-8")).hexdigest()
        sources.append({
            "source_number": start_number + len(sources),
            "source_type": "external_reference",
            "source_label": "External Reference",
            "source_name": name,
            "document_id": None,
            "document_key": f"web:{identity}",
            "document_name": name,
            "document_version": None,
            "document_type": "website",
            "page_number": None,
            "heading": None,
            "section": None,
            "subsection": None,
            "parent_section": None,
            "evidence_id": f"web-{identity[:16]}",
            "text": excerpt,
            "url": safe_url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "relevance_score": _provider_score(result, rank),
            "confidence_score": 0.0,
            "score_components": {
                "provider_rank_score": _provider_score(result, rank),
                "tavily_raw_content": 1.0,
            },
            "context_only": False,
        })
        if len(sources) == count:
            break
    return WebSearchOutcome(sources, "ok" if sources else "no_results")
