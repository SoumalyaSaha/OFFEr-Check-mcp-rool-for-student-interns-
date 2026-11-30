"""Company-website checks: reachability, age, careers page, role listed.

All requests are bounded by the shared 5s timeout and degrade to ``unverified``.
"""

from __future__ import annotations

import re

from .models import CheckResult, clear, finding, unverified
from .network import age_check, fetch_text

__all__ = ["check_domain"]

CAREERS_PATHS = ("/careers", "/jobs", "/join-us", "/careers/jobs", "/about/careers")

# Below this much readable text we cannot judge a page: it is an app shell.
_MIN_READABLE = 200


def _normalize_domain(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().lower()
    text = re.sub(r"^[a-z]+://", "", text)
    text = text.split("/")[0].split("?")[0].strip(".")
    if not text or "." not in text or " " in text:
        return None
    if not re.fullmatch(r"[a-z0-9.\-]+", text):
        return None
    return text


def _words(value: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", value.lower()) if len(word) > 2]


def _flatten(value: str) -> str:
    return "".join(re.findall(r"[a-z0-9]+", value.lower()))


def _identity_check(text: str, company_name: str | None) -> CheckResult:
    if not company_name or not company_name.strip():
        return unverified("site_identity", "no company name was provided")
    if len(text) < _MIN_READABLE:
        return unverified(
            "site_identity", "the page is script-rendered; could not read its text"
        )
    if _flatten(company_name) in _flatten(text):
        return clear("site_identity", "The website names the company the offer claims.")
    return finding(
        "site_identity",
        "medium",
        f'The website does not mention "{company_name}" anywhere.',
    )


def _role_check(text: str, role: str | None) -> CheckResult | None:
    if not role or not role.strip():
        return None
    if len(text) < _MIN_READABLE:
        return unverified(
            "role_listed", "the careers page is script-rendered; could not read it"
        )
    tokens = _words(role)
    if not tokens:
        return unverified("role_listed", "the role name has nothing to search for")
    missing = [token for token in tokens if token not in text.lower()]
    if not missing:
        return clear("role_listed", f'The role "{role}" appears on the careers page.')
    return unverified(
        "role_listed",
        f'The role "{role}" was not visible on the careers page; job listings are '
        "often loaded dynamically.",
    )


def _find_careers(base: str) -> tuple[str | None, str, bool]:
    """Return (url, text, saw_network_error)."""
    saw_error = False
    for path in CAREERS_PATHS:
        try:
            status, text = fetch_text(f"{base}{path}")
        except Exception:
            saw_error = True
            continue
        if status == 200:
            return f"{base}{path}", text, False
    return None, "", saw_error


def check_domain(
    domain: str, company_name: str, role: str | None = None
) -> list[CheckResult]:
    """Run every website check. Returns results in a stable order."""
    root = _normalize_domain(domain)
    if root is None:
        return [unverified("website", "not a valid domain")]

    base = f"https://{root}"
    try:
        status, text = fetch_text(base)
    except Exception:
        base = f"http://{root}"
        try:
            status, text = fetch_text(base)
        except Exception:
            unreachable = [
                unverified("site_reachable"),
                unverified("site_identity"),
                unverified("careers_page"),
            ]
            if role:
                unreachable.append(unverified("role_listed", "no page to check"))
            unreachable.append(age_check(root))
            return unreachable

    results: list[CheckResult] = []

    if status >= 400:
        results.append(
            finding("site_reachable", "medium", f"The website returned HTTP {status}.")
        )
    else:
        results.append(clear("site_reachable", f"The website responded (HTTP {status})."))

    results.append(_identity_check(text, company_name))

    careers_url, careers_text, saw_error = _find_careers(base)
    if careers_url:
        results.append(
            clear("careers_page", f"A careers page exists at {careers_url}.")
        )
        role_result = _role_check(careers_text, role)
        if role_result is not None:
            results.append(role_result)
    elif saw_error:
        results.append(unverified("careers_page"))
        if role:
            results.append(unverified("role_listed", "no careers page to check"))
    else:
        results.append(
            finding(
                "careers_page",
                "low",
                "No careers or jobs page was found at the usual paths.",
            )
        )
        if role:
            results.append(
                unverified("role_listed", "the site has no careers page to check")
            )

    results.append(age_check(root))
    return results
