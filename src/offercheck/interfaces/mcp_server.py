"""OfferCheck MCP server.

Transport is stdio, so **stdout belongs to the protocol**. Anything diagnostic
must go to stderr (use ``log`` below, never ``print``).
"""

from __future__ import annotations

import os
import sys

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x, where the class was called FastMCP
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

from .. import __version__
from ..core.analyze import analyze
from ..core.checks.domain import check_domain
from ..core.checks.email import check_email
from ..core.checks.search import search_presence
from ..core.checks.text import scan_text
from ..core.checks.xray import gather_xray
from ..core.report import build_report
from ..core.voting import DISCLAIMER
from . import live

mcp = FastMCP("offercheck")


def log(message: str) -> None:
    """Write a diagnostic line to stderr."""
    print(f"[offercheck] {message}", file=sys.stderr, flush=True)


@mcp.tool()
async def ping() -> dict:
    """Check that the OfferCheck server is alive.

    WHEN TO CALL: only during setup or debugging, to confirm the MCP server
    connected. This tool does no network access and no analysis. If a user asks
    whether OfferCheck is working, call this once and report the result.

    Returns:
        ok, server name, version, and the tools currently exposed.
    """
    names = sorted(tool.name for tool in await mcp.list_tools())
    return {"ok": True, "server": "offercheck", "version": __version__, "tools": names}


@mcp.tool()
def scan_offer_text(text: str) -> dict:
    """Scan offer text for payment demands, pressure tactics, and credential requests.

    WHEN TO CALL: first, whenever the user pastes or describes a job/internship
    offer. Pass the offer's own words — the message body, not your summary of
    it. If you only have a screenshot, transcribe the visible text first.

    Args:
        text: The raw offer text, as written by the sender.

    Returns:
        {"checks": [...]} where every check has name, triggered, severity,
        reason, and verified. Pass them unchanged to ``score_offer``.

    The scan never repeats identifying numbers back to you: if the message
    contains an ID, account, or card-like number, it is not echoed.
    """
    return {
        "checks": [result.to_dict() for result in scan_text(text)],
        "disclaimer": DISCLAIMER,
    }


@mcp.tool()
def check_sender_email(email: str, company_name: str | None = None) -> dict:
    """Check who really sent an offer: free mailbox, DNS, domain age, lookalikes.

    WHEN TO CALL: whenever the offer names a sender address, and before calling
    ``score_offer``. Pass ``company_name`` exactly as the offer writes it so the
    lookalike check has something to compare against; without it that check
    returns "could not verify".

    Live DNS and WHOIS, 5 second cap per call. Offline, checks come back
    unverified rather than failing — report that honestly instead of treating it
    as a pass.

    Args:
        email: The sender address, e.g. "hr@acme-careers.co".
        company_name: The employer the offer claims to be from, if known.

    Returns:
        {"checks": [...]} with the same five fields as ``scan_offer_text``.

    Remind the user that a clean domain check is not proof of identity. Tell
    them to call the company using the number on its official website, and never
    to pay a fee or share OTPs, bank details, or passwords.
    """
    return {
        "checks": [result.to_dict() for result in check_email(email, company_name)],
        "disclaimer": DISCLAIMER,
    }


@mcp.tool()
def check_company_domain(
    domain: str, company_name: str, role: str | None = None
) -> dict:
    """Check a company website: reachable, old enough, careers page, role listed.

    WHEN TO CALL: when the offer names a website, or after
    ``check_sender_email`` gives you a domain worth confirming.

    Pass the bare domain ("acme.com"). Pass ``role`` exactly as the offer states
    it. A role that cannot be seen on a JavaScript-rendered careers page comes
    back unverified, never as a finding.

    Args:
        domain: Bare domain of the company, e.g. "acme.com".
        company_name: The employer name the offer claims.
        role: The job title, if the offer states one.

    Returns:
        {"checks": [...]} with the same five fields as the other tools.

    Tell the user that no website check proves the offer is real. They should
    confirm the vacancy on the company's own careers page reached from a search
    engine, never from a link in the message.
    """
    return {
        "checks": [r.to_dict() for r in check_domain(domain, company_name, role)],
        "disclaimer": DISCLAIMER,
    }


@mcp.tool()
def check_company_xray(
    company: str,
    claimed_years: float | None = None,
    claimed_employees: int | None = None,
    incorporation_date: str | None = None,
    incorporation_status: str | None = None,
    funding_evidence: str | None = None,
) -> dict:
    """Check registry facts: incorporation age and status, claim consistency, funding.

    WHEN TO CALL: when the offer makes claims about the company's age, size, or
    funding, or when you can read an incorporation date from a registry search.
    Runs before ``score_offer``.

    Zero-key behaviour: if ``OPENCORPORATES_KEY`` is unset and you pass no
    ``incorporation_date``, every registry check comes back unverified. That is
    not a red flag — pass the date you found on MCA21 and the consistency check
    starts working.

    Do not scrape LinkedIn, Glassdoor, Indeed, or Naukri, and do not look up
    information about individual people. Only company-level facts belong here.
    A small, unfunded, or unlisted company must never be reported as suspicious
    for those reasons alone.

    Args:
        company: Registered or trading name.
        claimed_years: Years in business the offer claims, if stated.
        claimed_employees: Employee count the offer claims, if stated.
        incorporation_date: ISO date (YYYY-MM-DD) from a registry lookup.
        incorporation_status: Registry status, e.g. "Active" or "Struck Off".
        funding_evidence: One or two lines from a funding-news snippet, if you
            found any. Absence of funding is never a risk signal.

    Returns:
        {"checks": [...], "facts": {...}}.
    """
    checks, facts = gather_xray(
        company=company,
        claimed_years=claimed_years,
        claimed_employees=claimed_employees,
        incorporation_date=incorporation_date,
        incorporation_status=incorporation_status,
        funding_evidence=funding_evidence,
    )
    return {
        "checks": [r.to_dict() for r in checks],
        "facts": facts.as_dict(),
        "disclaimer": DISCLAIMER,
    }


@mcp.tool()
def check_search_presence(
    company: str,
    role: str | None = None,
    search_results: list[dict] | None = None,
) -> dict:
    """Check whether the company and this role are visible in public search.

    WHEN TO CALL: after the other checks, when you want to know whether a real
    posting exists. Run it before ``score_offer``.

    Zero-key mode: with no search provider configured this returns
    ``queries`` and a "could not verify (no search provider configured)" check.
    In that case run those queries with your own web search, then call this tool
    again with ``search_results`` — a list of {title, url, snippet}. Use the
    snippets as written; do not summarise them.

    With a key, set SEARCH_PROVIDER=tavily (or brave) and put up to four keys in
    .env as SEARCH_API_KEY, SEARCH_API_KEY_2, SEARCH_API_KEY_3,
    SEARCH_API_KEY_4. Keys rotate automatically; a rate limit, quota error, or
    timeout on one key simply retries the query with the next key. Keys are
    never printed, logged, or included in any result.

    Never scrape LinkedIn, Indeed, Glassdoor, Naukri, or Unstop pages yourself.
    Read only what the search snippets say, and never record anything about an
    individual person.

    Args:
        company: Company name to search for.
        role: The role claimed by the offer, if any.
        search_results: Snippets you already gathered, if you ran the queries.

    Returns:
        {"checks": [...], "queries": [...], "sources_checked": [...],
        "signals": {role_posted, headcount, review_count, funding}}.

    A role that cannot be found is not evidence of fraud — small companies and
    unlisted roles are normal. Report it as not verified, never as a warning.
    """
    result, meta = search_presence(company, role, external=search_results)
    return {
        "checks": [result.to_dict()],
        "queries": meta["queries"],
        "provider": meta["provider"],
        "sources_checked": meta["sources_checked"],
        "signals": meta["signals"],
        "disclaimer": DISCLAIMER,
    }


@mcp.tool()
def score_offer(
    findings: list[dict],
    company_domain: str | None = None,
    sources_checked: list[str] | None = None,
) -> dict:
    """Combine every check into a verdict, a score, and a readable report.

    WHEN TO CALL: last, after the check tools. Pass the ``checks`` arrays from
    ``scan_offer_text``, ``check_sender_email``, ``check_company_domain``, and
    ``check_company_xray`` concatenated into one list. Do not call this with
    results you invented.

    The verdict comes from group votes, not from the score: five groups (money,
    identity, footprint, quality, company_xray) each vote scam, risky, ok, or
    abstain. ``trust_score`` is clamped into the verdict's band so the two never
    contradict.

    Args:
        findings: Every check dict collected so far.
        company_domain: The company domain, if known, for the verify links.

    Returns:
        {trust_score, verdict, votes, tally, summary, flags, passed_checks,
        unverified_checks, verify_links, text_meter, disclaimer, xray_report}.

    Report the verdict in plain language and never call an offer approved,
    genuine, or safe. The strongest wording available is "no major warning
    signs found". Always repeat that OfferCheck flags risk signals and cannot
    certify an offer as genuine, and tell the user to check MCA21 and the
    company's official site before sharing documents or money.
    """
    report = build_report(findings, company_domain=company_domain, sources_checked=sources_checked)
    return _attach_live(report)


def _attach_live(report: dict) -> dict:
    """Add report_url/share_url; never let the web server break the tool."""
    public = live.to_public_report(report)
    try:
        base = live.ensure_live_server()
        if base:
            report_id = live.add_report(report)
            report = {**report, "report_url": f"{base}/report/{report_id}"}
    except Exception:
        # Web link is a convenience; text output must always survive.
        pass
    web_base_url = os.environ.get("WEB_BASE_URL")
    if web_base_url:
        try:
            report["share_url"] = live.make_share_url(web_base_url, public)
        except Exception:
            pass
    return report


@mcp.tool()
def analyze_offer(
    text: str | None = None,
    facts: dict | None = None,
    search_results: list[dict] | None = None,
) -> dict:
    """Run the whole X-ray in one call from pasted text and/or extracted facts.

    WHEN TO CALL: in MCP hosts that prefer a single tool over calling each
    check separately. For the granular flow, use the check tools followed by
    ``score_offer``. Both routes call the same ``core.analyze()``.

    Args:
        text: Raw offer text, if the user pasted it.
        facts: Optional dict of company, sender_email, domain, role, salary,
            claimed_years, claimed_employees, incorporation_date,
            incorporation_status, funding_evidence.
        search_results: Optional {title, url, snippet} list you gathered by
            running the queries returned in ``search_queries``.

    Returns: the full report JSON, identical to the web app's /analyze output.

    Never call any language model from here and never paste ID or card numbers
    into ``facts``. Report the verdict honestly; repeat the disclaimer.
    """
    return analyze(text=text, facts=facts, search_results=search_results)


def main() -> None:
    """Entry point for `offercheck-mcp` and `python server.py`."""
    from ..core.env import load_dotenv

    load_dotenv()
    log(f"starting v{__version__} on stdio")
    mcp.run()


if __name__ == "__main__":
    main()
