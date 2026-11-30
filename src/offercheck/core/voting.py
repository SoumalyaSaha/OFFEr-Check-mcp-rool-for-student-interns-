"""Group voting engine: turns check results into one verdict.

Five groups vote. A group that saw nothing wrong votes ``ok``; a group with no
verified evidence abstains. Missing evidence is never a finding.

Honesty overrides, in order: the money veto runs first, a verdict of Looks OK
needs a clean identity vote, and score is always clamped into the verdict band.
"""

from __future__ import annotations

from enum import IntEnum

from .checks.models import SEVERITY_RANK, SEVERITY_WEIGHT, CheckResult

__all__ = ["score_offer", "Verdict", "DISCLAIMER", "GROUPS"]

DISCLAIMER = "OfferCheck flags risk signals. It cannot certify an offer as genuine."


class Verdict(IntEnum):
    NOT_ENOUGH_DATA = -1
    LIKELY_SCAM = 0
    SUSPICIOUS = 1
    LOOKS_OK = 2


VERDICT_LABELS = {
    Verdict.NOT_ENOUGH_DATA: "Not enough data",
    Verdict.LIKELY_SCAM: "Likely Scam",
    Verdict.SUSPICIOUS: "Suspicious",
    Verdict.LOOKS_OK: "Looks OK",
}

BANDS = {
    Verdict.LIKELY_SCAM: (0, 35),
    Verdict.SUSPICIOUS: (36, 65),
    Verdict.LOOKS_OK: (66, 100),
}

GROUPS = ("money", "identity", "footprint", "quality", "company_xray")

GROUP_LABELS = {
    "money": "Money",
    "identity": "Identity",
    "footprint": "Footprint",
    "quality": "Offer quality",
    "company_xray": "Company X-ray",
    "other": "Other",
}

# Money checks that hard-veto a clean verdict, no matter how good the rest looks.
VETO_CHECKS = {"fee_request", "credential_request"}

_NAME_GROUP = {
    "offer_text": "quality",
    "fee_request": "money",
    "refund_hook": "money",
    "credential_request": "money",
    "free_email_provider": "identity",
    "lookalike_domain": "identity",
    "mx_records": "identity",
    "domain_age": "identity",
    "email_address": "identity",
    "site_reachable": "footprint",
    "site_identity": "footprint",
    "careers_page": "footprint",
    "role_listed": "footprint",
    "search_presence": "footprint",
    "website": "footprint",
    "urgency": "quality",
    "no_interview": "quality",
    "unrealistic_pay": "quality",
    "chat_only_contact": "quality",
    "guaranteed_job": "quality",
    "incorporation_age": "company_xray",
    "claim_consistency": "company_xray",
    "funding_presence": "company_xray",
}


def _group(name: str) -> str:
    return _NAME_GROUP.get(name, "other")


def _rank(result: CheckResult) -> tuple[int, int, int]:
    severity = {"high": 3, "medium": 2, "low": 1}.get(result.severity, 0)
    return (int(result.verified), int(result.triggered), severity)


def _coerce(findings: object) -> list[CheckResult]:
    """Coerce to CheckResult and dedupe by name: one fact is one finding."""
    if not isinstance(findings, (list, tuple)):
        return []
    best: dict[str, CheckResult] = {}
    for item in findings:
        try:
            result = item if isinstance(item, CheckResult) else CheckResult(**item)
        except Exception:
            continue
        previous = best.get(result.name)
        if previous is None or _rank(result) > _rank(previous):
            best[result.name] = result
    return list(best.values())


def vote(results: list[CheckResult]) -> str:
    """One group's vote: scam, risky, ok, or abstain."""
    verified = [result for result in results if result.verified]
    if not verified:
        return "abstain"

    triggered = [result for result in verified if result.triggered]
    if not triggered:
        return "ok"

    if any(result.severity == "high" for result in triggered):
        return "scam"
    if len(triggered) >= 2:
        return "scam"
    # Majority only applies once a group has enough checks for the ratio to mean
    # something; otherwise one low finding would equal "scam".
    if len(verified) >= 3 and len(triggered) / len(verified) > 0.5:
        return "scam"
    return "risky"


def _xray_vote_for(results: list[CheckResult]) -> str:
    base = vote(results)
    if base != "scam":
        return base
    hard_fact = any(
        result.triggered
        and result.name == "incorporation_age"
        and result.severity == "high"
        for result in results
    )
    return "scam" if hard_fact else "risky"


def _clamp(score: int, verdict: Verdict) -> int:
    low, high = BANDS[verdict]
    return max(low, min(high, score))


def _meter(score: int, verdict: Verdict) -> str:
    filled = max(0, min(10, round(score / 10)))
    bar = "#" * filled + "-" * (10 - filled)
    return f"Trust: {score}/100 [{bar}] {VERDICT_LABELS[verdict].upper()}"


def score_offer(
    findings,
    company_domain: str | None = None,
    sources_checked: list[str] | None = None,
) -> dict:
    """Aggregate every check result into a verdict, a score, and a report."""
    results = [r for r in _coerce(findings) if r.verified]
    every = _coerce(findings)

    grouped: dict[str, list[CheckResult]] = {group: [] for group in GROUPS}
    for result in results:
        grouped.setdefault(_group(result.name), []).append(result)

    votes: dict[str, str] = {group: vote(grouped.get(group, [])) for group in GROUPS}
    votes["company_xray"] = _xray_vote_for(grouped.get("company_xray", []))
    for extra in set(grouped) - set(GROUPS):
        votes[extra] = vote(grouped[extra])

    voting = [group for group in GROUPS if votes.get(group) != "abstain"]
    scam_votes = sum(1 for group in GROUPS if votes.get(group) == "scam")
    risky_votes = sum(1 for group in GROUPS if votes.get(group) == "risky")

    vetoed = any(r.triggered and r.name in VETO_CHECKS for r in results)

    if not voting:
        verdict = Verdict.NOT_ENOUGH_DATA
    elif vetoed:
        verdict = Verdict.LIKELY_SCAM if scam_votes >= 2 else Verdict.SUSPICIOUS
    elif len(voting) < 2:
        verdict = Verdict.NOT_ENOUGH_DATA
    elif scam_votes >= 3:
        verdict = Verdict.LIKELY_SCAM
    elif scam_votes >= 1 or (scam_votes + risky_votes) >= 2:
        verdict = Verdict.SUSPICIOUS
    else:
        verdict = Verdict.LOOKS_OK
        # Passing company checks prove the company exists, not that this offer
        # came from it: identity has to affirmatively pass, or money has to.
        if not (votes.get("identity") == "ok" or votes.get("money") == "ok"):
            verdict = Verdict.SUSPICIOUS
        # A suspicious sender is disqualifying even when money is clean.
        if votes.get("identity") == "risky":
            verdict = Verdict.SUSPICIOUS

    triggered = [r for r in results if r.triggered]
    risk = min(100, sum(SEVERITY_WEIGHT.get(r.severity, 5) for r in triggered))
    score = 100 - risk
    if verdict is Verdict.NOT_ENOUGH_DATA:
        score = 50
    else:
        score = _clamp(score, verdict)

    flags = [
        {"name": r.name, "severity": r.severity, "reason": r.reason}
        for r in sorted(triggered, key=lambda r: (SEVERITY_RANK.get(r.severity, 3), r.name))
    ]
    flagged = scam_votes + risky_votes
    tally = f"{flagged} of {len(voting)} groups flagged this"

    summary = tally
    if votes.get("identity") == "abstain":
        summary += ". Sender not checked."
    elif flagged == 0:
        summary += ". No major warning signs found."

    return {
        "trust_score": score,
        "verdict": VERDICT_LABELS[verdict],
        "votes": votes,
        "tally": tally,
        "summary": summary,
        "flags": flags,
        "passed_checks": [
            {"name": r.name, "reason": r.reason} for r in results if not r.triggered
        ],
        "unverified_checks": [
            {"name": r.name, "reason": r.reason} for r in every if not r.verified
        ],
        "verify_links": _links(company_domain),
        "sources_checked": list(sources_checked or []),
        "text_meter": _meter(score, verdict),
        "conclusion": _conclusion(verdict, votes, flags),
        "report_text": _meter(score, verdict) + "\n" + _conclusion(verdict, votes, flags),
        "disclaimer": DISCLAIMER,
        "xray_report": _xray_report(grouped.get("company_xray", []), votes),
    }


def _limit_words(text: str, limit: int) -> str:
    return " ".join(text.split()[:limit])


def _conclusion(verdict: Verdict, votes: dict[str, str], flags: list[dict]) -> str:
    """A deterministic sentence, never written by a model, max 25 words."""
    suffix = " Sender was not checked." if votes.get("identity") == "abstain" else ""

    if verdict is Verdict.LIKELY_SCAM:
        reason = (flags[0]["reason"] if flags else "a verified high-risk request")
        reason = reason.rstrip(".").lower()
        base = "Don't pay, don't share documents, and don't reply. This offer shows "
        base += _limit_words(reason, 10 if suffix else 14)
    elif verdict is Verdict.SUSPICIOUS:
        base = "Don't pay or share anything yet. Verify the sender and company first."
    elif verdict is Verdict.LOOKS_OK:
        base = "No major warning signs found, but verify the sender and company before sharing documents."
    else:
        base = (
            "We couldn't verify enough to give a verdict. "
            "Check the company's official site before you go further."
        )

    return (_limit_words(base, 25 - (4 if suffix else 0)) + suffix).strip()


def _links(company_domain: str | None) -> list[dict]:
    site = (
        f"https://{company_domain}"
        if company_domain
        else "https://www.google.com/search?q=company+careers"
    )
    return [
        {"label": "MCA21 company search", "url": "https://www.mca.gov.in/"},
        {
            "label": f"Official site: {company_domain}" if company_domain else "Company website",
            "url": site,
        },
        {"label": "Report it — cybercrime.gov.in", "url": "https://cybercrime.gov.in/"},
    ]


def _xray_report(members: list[CheckResult], votes: dict[str, str]) -> dict | None:
    if not members:
        return None
    return {
        "group": "company_xray",
        "vote": votes.get("company_xray", "abstain"),
        "findings": [
            {"name": r.name, "severity": r.severity, "reason": r.reason}
            for r in members
            if r.triggered
        ],
        "not_verified": [
            {"name": r.name, "reason": r.reason} for r in members if not r.verified
        ],
        "note": "Small, unfunded, or unlisted companies are not penalised. "
        "X-ray only raises hard facts.",
    }
