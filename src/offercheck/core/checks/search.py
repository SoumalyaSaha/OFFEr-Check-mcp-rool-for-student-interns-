"""Public search presence: is this company and this role findable?

Providers are pluggable and normalised to ``Hit(title, url, snippet)``. Snippets
are the only evidence source — never an LLM-written summary. No provider or a
provider failure means the check abstains, which is not a red flag.

Nothing here scrapes a job board. We query a search API and read the snippets it
returns, exactly like a person searching would.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from .models import CheckResult, clear, unverified
from .network import TIMEOUT

__all__ = ["search_presence", "build_queries", "Hit", "provider_name", "KeyRotator"]

PROVIDER_ENV = "SEARCH_PROVIDER"
KEY_ENV = "SEARCH_API_KEY"

TAVILY_URL = "https://api.tavily.com/search"
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"

HEADCOUNT_RE = re.compile(r"(\d[\d,]{0,6})\+?\s*(?:employees|people|staff|team members)", re.I)
REVIEW_RE = re.compile(r"([\d,]{1,7})\+?\s*(?:reviews|ratings)", re.I)
FUNDING_RE = re.compile(
    r"\b(?:seed|pre-seed|series\s+[a-e]|funding|raised|backed\s+by|investors?)\b", re.I
)


@dataclass(frozen=True)
class Hit:
    title: str
    url: str
    snippet: str


def provider_name() -> str:
    """Which search provider is configured. Never invents one."""
    return (os.environ.get(PROVIDER_ENV) or "none").strip().lower()


def build_queries(company: str, role: str | None = None) -> list[str]:
    """The queries a person would run, one per evidence pool."""
    role_part = f' "{role}"' if role else ""
    queries = [
        f'site:unstop.com "{company}"{role_part}',
        f'site:linkedin.com/jobs "{company}"{role_part}',
        f'site:naukri.com "{company}"{role_part}',
        f'site:indeed.com "{company}"{role_part}',
        f'(site:glassdoor.co.in OR site:ambitionbox.com) "{company}" reviews',
        f'"{company}" funding OR "series A" OR YC',
        f'"{company}" employees headcount',
    ]
    return queries


def _from_tavily(query: str, key: str) -> list[Hit]:
    response = httpx.post(
        TAVILY_URL,
        json={"api_key": key, "query": query, "max_results": 5},
        timeout=TIMEOUT,
        headers={"User-Agent": "OfferCheck/0.1"},
    )
    response.raise_for_status()
    return [
        Hit(
            title=str(item.get("title") or ""),
            url=str(item.get("url") or ""),
            snippet=str(item.get("content") or ""),
        )
        for item in response.json().get("results") or []
    ]


def _from_brave(query: str, key: str) -> list[Hit]:
    response = httpx.get(
        BRAVE_URL,
        params={"q": query, "count": 5},
        timeout=TIMEOUT,
        headers={
            "X-Subscription-Token": key,
            "Accept": "application/json",
            "User-Agent": "OfferCheck/0.1",
        },
    )
    response.raise_for_status()
    web = response.json().get("web") or {}
    return [
        Hit(
            title=str(item.get("title") or ""),
            url=str(item.get("url") or ""),
            snippet=str(item.get("description") or ""),
        )
        for item in web.get("results") or []
    ]


_PROVIDERS = {"tavily": _from_tavily, "brave": _from_brave}


def _external(external: object) -> list[Hit]:
    if not isinstance(external, (list, tuple)):
        return []
    hits: list[Hit] = []
    for item in external:
        if not isinstance(item, dict):
            continue
        hits.append(
            Hit(
                title=str(item.get("title") or ""),
                url=str(item.get("url") or ""),
                snippet=str(item.get("snippet") or item.get("content") or ""),
            )
        )
    return hits


_rotation_seed = 0


def _next_seed() -> int:
    """Advance the starting key between analyses, so one key isn't hammered."""
    global _rotation_seed
    _rotation_seed += 1
    return _rotation_seed


class KeyRotator:
    """Round-robin over up to four keys; any failure moves to the next key.

    Nothing here stores a key beyond this in-memory request; keys are never
    included in reasons, metadata, or logs.
    """

    def __init__(self, keys: object, start: int | None = None):
        raw = keys if isinstance(keys, (list, tuple)) else ([keys] if isinstance(keys, str) else [])
        self.keys: list[str] = list(
            dict.fromkeys(k.strip() for k in raw if isinstance(k, str) and k.strip())
        )
        self.index = (start if start is not None else _next_seed()) % max(1, len(self.keys))
        self.uses = 0

    def __bool__(self) -> bool:
        return bool(self.keys)

    def take(self) -> str | None:
        if not self.keys:
            return None
        key = self.keys[self.index]
        self.index = (self.index + 1) % len(self.keys)
        self.uses += 1
        return key


def _key_pool(key: object = None) -> list[str]:
    """Four env keys by default; a list argument is used for tests or overrides."""
    if key is not None:
        raw: list[object] = list(key) if isinstance(key, (list, tuple)) else [key]
    else:
        combined = os.environ.get("SEARCH_API_KEYS", "")
        if combined.strip():
            raw = [part.strip() for part in combined.split(",")]
        else:
            raw = [os.environ.get(KEY_ENV, "")]
            raw += [os.environ.get(f"{KEY_ENV}_{n}", "") for n in range(2, 5)]
    return [k.strip() for k in raw if isinstance(k, str) and k.strip()]


def _collect(
    queries: list[str], provider: str, rotator: KeyRotator
) -> tuple[list[Hit], int]:
    """Run the queries; on any error retry the query with the next key."""
    hits: list[Hit] = []
    errors = 0
    cache: dict[str, list[Hit]] = {}
    for query in queries:
        if query in cache:
            hits.extend(cache[query])
            continue
        found: list[Hit] | None = None
        for _attempt in range(len(rotator.keys)):
            key = rotator.take()
            if key is None:
                break
            try:
                found = _PROVIDERS[provider](query, key)
                break
            except Exception:
                # Never include the exception text: it can echo the key.
                errors += 1
        if found is None:
            continue
        cache[query] = found
        hits.extend(found)
    return hits, errors


def _sources(hits: list[Hit]) -> list[str]:
    seen: list[str] = []
    for hit in hits:
        host = urlparse(hit.url).netloc.lower()
        if host and host not in seen:
            seen.append(host)
    return seen


def search_presence(
    company: str,
    role: str | None = None,
    external: object = None,
    provider: str | None = None,
    key: object = None,
) -> tuple[CheckResult, dict]:
    """One CheckResult plus the signals found, for the report.

    ``key`` may be a single key or a list of up to four; by default the pool is
    read from SEARCH_API_KEY, SEARCH_API_KEY_2..4 (or SEARCH_API_KEYS).
    """
    queries = build_queries(company, role)
    provider = (provider or provider_name() or "none").strip().lower()
    rotator = KeyRotator(_key_pool(key))

    hits = _external(external)
    errors = 0
    if provider in _PROVIDERS and rotator:
        extra, errors = _collect(queries, provider, rotator)
        hits.extend(extra)

    meta = {
        "queries": queries,
        "provider": provider if provider in _PROVIDERS else "none",
        "keys_available": len(rotator.keys),
        "sources_checked": _sources(hits),
        "signals": {
            "role_posted": None,
            "headcount": None,
            "review_count": None,
            "funding": None,
        },
    }

    if not hits:
        if provider not in _PROVIDERS or not rotator:
            return (
                unverified(
                    "search_presence",
                    "could not verify (no search provider configured)",
                ),
                meta,
            )
        if errors:
            return (
                unverified("search_presence", "could not verify (search provider error)"),
                meta,
            )
        return unverified("search_presence", "could not verify (no public results)"), meta

    blob = " ".join(f"{hit.title} {hit.snippet}" for hit in hits)

    headcount = HEADCOUNT_RE.search(blob)
    if headcount:
        meta["signals"]["headcount"] = headcount.group(1)
    reviews = REVIEW_RE.search(blob)
    if reviews:
        meta["signals"]["review_count"] = reviews.group(1)
    meta["signals"]["funding"] = bool(FUNDING_RE.search(blob))

    if role:
        tokens = [word for word in re.findall(r"[a-z0-9]+", role.lower()) if len(word) > 2]
        matched = None
        for hit in hits:
            haystack = f"{hit.title} {hit.snippet}".lower()
            if tokens and all(token in haystack for token in tokens):
                matched = hit
                break
        if matched is None:
            meta["signals"]["role_posted"] = False
            return (
                unverified(
                    "search_presence",
                    "could not verify (no public posting of this role)",
                ),
                meta,
            )
        meta["signals"]["role_posted"] = True
        host = urlparse(matched.url).netloc.lower() or "the public web"
        return clear("search_presence", f'The role appears posted on {host}.'), meta

    meta["signals"]["role_posted"] = None
    return clear("search_presence", "Public search finds the company online."), meta
