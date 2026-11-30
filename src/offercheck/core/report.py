"""The single JSON report consumed by both interfaces.

Reshapes the voting result into the report contract: per-group X-ray sections,
facts_used, sources_checked, and the deterministic conclusion.
"""

from __future__ import annotations

import re

from .checks.models import CheckResult
from .voting import GROUPS, _coerce, _group, score_offer

__all__ = ["build_report"]


def _safe(value: object) -> object:
    """Never echo an ID-like or card/account-like number into the report."""
    if not isinstance(value, str):
        return value
    return re.sub(r"(?:\d[\s-]*){9,}", "[redacted]", value)


def _facts_used(facts: dict | None) -> dict:
    banned = {"aadhaar", "aadhar", "pan", "passport", "card", "account", "cvv", "otp", "pin"}
    clean: dict = {}
    for key, value in (facts or {}).items():
        tokens = set(re.split(r"[^a-z0-9]+", key.lower()))
        if key.startswith("_") or tokens & banned:
            continue
        clean[key] = _safe(value)
    return clean


def _xray_card(facts: dict | None) -> dict:
    xray = (facts or {}).get("_xray") or {}
    return {
        "registered": "Found" if xray.get("incorporation_date") else "Not found",
        "status": xray.get("status") or "Not found",
        "funding": "Found" if (facts or {}).get("funding_evidence") else "Not found",
        "headcount": (facts or {}).get("claimed_employees") or "Not found",
    }


def build_report(
    findings,
    facts: dict | None = None,
    company_domain: str | None = None,
    sources_checked: list[str] | None = None,
    search_queries: list[str] | None = None,
) -> dict:
    """Produce the complete report from already-collected check results."""
    report = score_offer(findings, company_domain, sources_checked)
    results: list[CheckResult] = _coerce(findings)

    sections: dict = {}
    for group in GROUPS:
        members = [r for r in results if _group(r.name) == group]
        sections[group] = {
            "vote": report["votes"].get(group, "abstain"),
            "findings": [
                {"name": r.name, "severity": r.severity, "reason": r.reason}
                for r in members
                if r.triggered and r.verified
            ],
            "passed": [
                {"name": r.name, "reason": r.reason}
                for r in members
                if not r.triggered and r.verified
            ],
            "could_not_verify": [
                {"name": r.name, "reason": r.reason} for r in members if not r.verified
            ],
        }

    sections["company_xray"]["card"] = _xray_card(facts)
    report["xray_report"] = sections
    report["facts_used"] = _facts_used(facts)
    report["sources_checked"] = list(dict.fromkeys(report["sources_checked"]))
    if search_queries:
        report["search_queries"] = list(search_queries)
    return report
