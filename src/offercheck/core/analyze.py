"""The one orchestration function both front doors call.

It runs the pure-Python checks from extracted facts and pasted text, then
builds the report. No MCP, HTTP, or model code lives here.
"""

from __future__ import annotations

from .checks.domain import check_domain
from .checks.email import check_email
from .checks.search import search_presence
from .checks.text import scan_text
from .checks.xray import gather_xray
from .report import build_report

__all__ = ["analyze"]


def analyze(
    text: str | None = None,
    facts: dict | None = None,
    search_results: object = None,
    sources_checked: list[str] | None = None,
) -> dict:
    """Run every check we have evidence for and return the report JSON."""
    facts = dict(facts or {})
    company = facts.get("company")
    role = facts.get("role")
    email = facts.get("sender_email")
    domain = facts.get("domain")

    collected: list[dict] = []
    if text and text.strip():
        collected.extend(result.to_dict() for result in scan_text(text))

    if email:
        collected.extend(r.to_dict() for r in check_email(str(email), company))

    if domain:
        collected.extend(
            r.to_dict() for r in check_domain(str(domain), company or "", role)
        )

    search_queries: list[str] = []
    if company:
        xray_checks, xray_facts = gather_xray(
            str(company),
            claimed_years=facts.get("claimed_years"),
            claimed_employees=facts.get("claimed_employees"),
            incorporation_date=facts.get("incorporation_date"),
            incorporation_status=facts.get("incorporation_status"),
            funding_evidence=facts.get("funding_evidence"),
        )
        collected.extend(r.to_dict() for r in xray_checks)
        facts["_xray"] = xray_facts.as_dict()

        search_check, meta = search_presence(str(company), role, external=search_results)
        collected.append(search_check.to_dict())
        sources = list(sources_checked or []) + meta["sources_checked"]
        search_queries = meta["queries"]
    else:
        sources = list(sources_checked or [])

    return build_report(
        collected,
        facts=facts,
        company_domain=str(domain) if domain else None,
        sources_checked=sources,
        search_queries=search_queries,
    )
