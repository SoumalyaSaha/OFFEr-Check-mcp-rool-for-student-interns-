"""Rule-based scan of the raw offer text.

Pure functions, no network, no LLM. Same text in, same results out.
"""

from __future__ import annotations

import re

from ... import rules
from .models import CheckResult, clear, finding, unverified

__all__ = ["scan_text"]

_MONTHLY = re.compile(r"(?:per|/|a|each)\s*(?:month|mo\b)|monthly|\bpm\b", re.I)
_ANNUAL = re.compile(r"per\s+annum|/\s*(?:yr|year)|\bp\.?\s?a\.?\b|annually|per\s+year", re.I)
_AMOUNT = re.compile(
    r"(?P<cur>rs\.?\s?|inr\s?|₹\s?|usd\s?|\$\s?)?"
    r"(?P<num>\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<unit>lakhs?|lacs?|lpa|k\b)?",
    re.I,
)


def _monthly_inr(text: str) -> list[float]:
    """Amounts in the text that we can read as a monthly INR figure.

    Only amounts with an explicit currency, unit, or pay period are considered,
    so years, percentages, and dates stay out of it.
    """
    found: list[float] = []
    for match in _AMOUNT.finditer(text):
        currency = (match.group("cur") or "").strip().lower()
        if currency.startswith("$") or currency.startswith("usd"):
            continue  # no FX guessing without a key or network call
        if text[match.end() : match.end() + 1] == "%":
            continue

        unit = (match.group("unit") or "").lower()
        try:
            number = float(match.group("num").replace(",", ""))
        except (ValueError, OverflowError):
            continue

        if unit == "lpa":
            base, period = number * 100_000, "annual"
        elif unit in {"lakh", "lakhs", "lac", "lacs"}:
            base, period = number * 100_000, "annual"
        elif unit == "k":
            base, period = number * 1_000, "monthly"  # "50k a month"
        else:
            base, period = number, None

        around = text[max(0, match.start() - 25) : match.end() + 30]
        if _MONTHLY.search(around):
            period = "monthly"
        elif _ANNUAL.search(around):
            period = "annual"

        if period is None:
            continue
        if not currency and not unit and base < 1_000:
            continue  # stray small number with no money context

        found.append(base if period == "monthly" else base / 12)
    return found


def scan_text(text: str) -> list[CheckResult]:
    """Run every rule in ``rules.py`` plus the pay check.

    Returns one ``CheckResult`` per rule, triggered or not, so the scorer can
    report what passed. Unreadable input returns a single unverified result
    rather than raising.
    """
    if not isinstance(text, str) or not text.strip():
        return [unverified("offer_text", "no offer text supplied")]

    results: list[CheckResult] = []
    for rule in rules.RULES:
        if any(re.search(pattern, text, re.I) for pattern in rule.patterns):
            results.append(finding(rule.id, rule.severity, rule.reason))
        else:
            results.append(clear(rule.id, rule.clean))

    inflated = [
        amount
        for amount in _monthly_inr(text)
        if amount > rules.FRESHER_MONTHLY_CEILING_INR
    ]
    if inflated:
        results.append(
            finding(
                "unrealistic_pay",
                "medium",
                f"Advertises about ₹{int(max(inflated)):,} a month for a fresher — "
                "far above typical pay, a common lure.",
            )
        )
    else:
        results.append(
            clear("unrealistic_pay", "Pay figures are not clearly unrealistic.")
        )

    return results
