"""Shared network primitives.

Bounded by ``TIMEOUT``, never raising for callers that do not want to catch,
but honest: a failure becomes ``unverified``, never a silent pass.
"""

from __future__ import annotations

import datetime as _dt
import re

import dns.resolver
import httpx
import whois as whois_lib

from .models import CheckResult, clear, finding, unverified

TIMEOUT = 5.0
AGE_THRESHOLD_DAYS = 180
USER_AGENT = "OfferCheck/0.1 (+job-offer risk checks)"

_TAGS = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.S | re.I)
_ANY_TAG = re.compile(r"<[^>]+>")


def _first_date(value: object) -> _dt.datetime | None:
    if isinstance(value, _dt.datetime):
        return value
    if isinstance(value, (list, tuple)):
        dates = [item for item in value if isinstance(item, _dt.datetime)]
        return min(dates) if dates else None
    return None


def mx_check(domain: str) -> CheckResult:
    """Does the domain publish mail servers at all?"""
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=TIMEOUT)
        if answers:
            return clear("mx_records", "The sender domain publishes mail servers.")
        return finding("mx_records", "medium", "The sender domain has no mail servers.")
    except dns.resolver.NXDOMAIN:
        return finding("mx_records", "high", "The sender domain does not exist in DNS.")
    except Exception:
        return unverified("mx_records")


def age_check(domain: str) -> CheckResult:
    """WHOIS creation date, flagged when the domain is younger than six months."""
    try:
        record = whois_lib.whois(domain, timeout=int(TIMEOUT))
        created = _first_date(getattr(record, "creation_date", None))
    except Exception:
        return unverified("domain_age")

    if created is None:
        return unverified("domain_age")

    if created.tzinfo is not None:
        created = created.astimezone(_dt.timezone.utc).replace(tzinfo=None)
    age_days = (_dt.datetime.utcnow() - created).days

    if age_days < 0:
        return unverified("domain_age")
    if age_days < AGE_THRESHOLD_DAYS:
        return finding(
            "domain_age",
            "medium",
            f"The domain was registered {age_days} days ago (under six months old).",
        )
    return clear("domain_age", f"The domain is about {age_days // 365} years old.")


def visible_text(html: str) -> str:
    """Crude HTML-to-text. No parser dependency, good enough for keyword checks."""
    without_scripts = _TAGS.sub(" ", html)
    return re.sub(r"\s+", " ", _ANY_TAG.sub(" ", without_scripts)).strip()


def fetch_text(url: str) -> tuple[int, str]:
    """GET a URL and return ``(status_code, visible_text)``.

    Raises on transport failure; callers decide what that means.
    """
    response = httpx.get(
        url,
        timeout=TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )
    return response.status_code, visible_text(response.text)
