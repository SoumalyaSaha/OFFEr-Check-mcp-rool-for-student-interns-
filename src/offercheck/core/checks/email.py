"""Sender-address checks: free providers, MX, domain age, lookalikes.

Every network call is bounded and every failure becomes an ``unverified``
result. This module never raises, including on malformed input.
"""

from __future__ import annotations

import re

from .models import CheckResult, clear, finding, unverified
from .network import age_check, mx_check

__all__ = ["check_email"]

FREE_PROVIDERS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.in",
    "yahoo.co.uk",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "msn.com",
    "proton.me",
    "protonmail.com",
    "icloud.com",
    "aol.com",
    "zoho.com",
    "yandex.com",
    "mail.com",
    "gmx.com",
    "rediffmail.com",
}

# Two-label public suffixes we care about. A full public-suffix list is
# overkill for a hackathon; this covers the common hiring markets.
_MULTI_SUFFIXES = {
    "co.uk", "co.in", "co.jp", "co.nz", "co.za", "co.id",
    "com.au", "com.br", "com.mx", "com.sg", "com.tr", "com.cn",
    "org.uk", "org.in", "net.in", "ac.in", "gov.in", "edu.in",
    "ac.uk", "gov.uk", "ne.jp", "or.jp",
}

_COMPANY_NOISE = {
    "pvt", "pvtltd", "ltd", "limited", "inc", "llc", "llp", "plc",
    "private", "company", "co", "corp", "corporation", "group", "technologies",
    "technology", "solutions", "services", "india",
}

_LOOKALIKE_HINTS = (
    "careers", "career", "jobs", "job", "hiring", "recruit", "recruitment",
    "hr", "official", "verify", "portal", "team", "apply", "opportunities",
)


def _registrable(domain: str) -> str:
    """Best-effort eTLD+1, e.g. mail.acme.co.in -> acme.co.in."""
    labels = [part for part in domain.lower().split(".") if part]
    if len(labels) <= 2:
        return ".".join(labels)
    if ".".join(labels[-2:]) in _MULTI_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _distance(a: str, b: str) -> int:
    """Levenshtein distance, iterative and small."""
    if a == b:
        return 0
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (char_a != char_b),
                )
            )
        previous = current
    return previous[-1]


def _company_words(company_name: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", company_name.lower())
    kept = [word for word in words if word not in _COMPANY_NOISE]
    return kept or words


def _company_token(company_name: str) -> str:
    return "".join(_company_words(company_name))


def _is_word_prefix(stem: str, words: list[str]) -> bool:
    """True when the domain is a whole-word prefix of the company name.

    Catches "Acme Robotics International" -> acmerobotics.com, while still
    letting "Acme Robotics" -> acmerobotic.com fall through to the typo check.
    """
    accumulated = ""
    for word in words:
        accumulated += word
        if accumulated == stem:
            return True
        if not stem.startswith(accumulated):
            return False
    return False


def _domain_stem(domain: str) -> str:
    return _registrable(domain).split(".")[0]


def _deconfuse(stem: str) -> str:
    """Undo common character swaps used to fake a domain: rn->m, vv->w, 0->o, 1->l."""
    return (
        stem.replace("rn", "m")
        .replace("vv", "w")
        .replace("0", "o")
        .replace("1", "l")
    )


def _lookalike_check(email_domain: str, company_name: str | None) -> CheckResult:
    if not company_name or not company_name.strip():
        return unverified(
            "lookalike_domain", "no company name was provided to compare against"
        )

    token = _company_token(company_name)
    stem = re.sub(r"[^a-z0-9]", "", _domain_stem(email_domain))

    if len(token) < 5 or not stem:
        return clear(
            "lookalike_domain", "The company name is too short to compare reliably."
        )

    if stem == token or _is_word_prefix(stem, _company_words(company_name)):
        return clear("lookalike_domain", "The sender domain matches the company name.")

    if token in stem:
        extra = stem.replace(token, "").strip("-_")
        hint = next((word for word in _LOOKALIKE_HINTS if word in extra), None)
        detail = f' with "{hint}" added' if hint else ""
        return finding(
            "lookalike_domain",
            "high",
            f'The sender domain imitates "{company_name}"{detail} — it is not their '
            "registered domain.",
        )

    full = re.sub(r"[^a-z0-9]", "", email_domain.lower())
    if token in full and token not in stem:
        return finding(
            "lookalike_domain",
            "high",
            f'"{company_name}" appears inside a domain it does not own — a common '
            "subdomain trick.",
        )

    if _distance(stem, token) <= 1:
        return finding(
            "lookalike_domain",
            "high",
            f'The sender domain is one character away from "{company_name}" — a '
            "typical lookalike.",
        )

    if _distance(_deconfuse(stem), token) <= 1:
        return finding(
            "lookalike_domain",
            "high",
            f'The sender domain spells "{company_name}" with lookalike characters — '
            "a deliberate imitation.",
        )

    return clear(
        "lookalike_domain", "The sender domain is not a lookalike of the company name."
    )


def check_email(email: str, company_name: str | None = None) -> list[CheckResult]:
    """Run every sender check. Returns results in a stable order."""
    results: list[CheckResult] = []

    if not isinstance(email, str) or "@" not in email:
        return [unverified("email_address", "not a valid email address")]

    local, _, domain = email.strip().rpartition("@")
    domain = domain.strip().lower().strip(".")
    if not local or not domain or "." not in domain:
        return [unverified("email_address", "not a valid email address")]

    root = _registrable(domain)

    if root in FREE_PROVIDERS:
        results.append(
            finding(
                "free_email_provider",
                "medium",
                f"Sent from a free {root} mailbox, not a company domain.",
            )
        )
    else:
        results.append(
            clear("free_email_provider", "Sent from a company-owned domain.")
        )

    results.append(mx_check(root))
    results.append(age_check(root))
    results.append(_lookalike_check(domain, company_name))
    return results
