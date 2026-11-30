"""Company X-ray: incorporation facts, claim consistency, funding presence.

Sources are deliberately boring: OpenCorporates when a key is present, or facts
the host model already read from a registry snippet. Nothing here scrapes
LinkedIn, Glassdoor, Indeed, Naukri, or any other people-data site, and nothing
records information about individuals.

Missing data is never a finding. An unknown company is not a scam company.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from dataclasses import dataclass

import httpx

from .models import CheckResult, clear, finding, unverified
from .network import TIMEOUT

__all__ = ["gather_xray", "Facts"]

OPENCORPORATES_URL = "https://api.opencorporates.com/v0.4/companies/search"

STUCK_OFF_STATUSES = (
    "struck off",
    "struck-off",
    "dissolved",
    "inactive",
    "liquidation",
    "liquidated",
    "wound up",
    "cancelled",
    "revoked",
)

NEW_COMPANY_DAYS = 180


@dataclass
class Facts:
    incorporation_date: _dt.date | None = None
    status: str | None = None
    source: str | None = None
    registry_name: str | None = None

    def as_dict(self) -> dict:
        return {
            "incorporation_date": self.incorporation_date.isoformat()
            if self.incorporation_date
            else None,
            "status": self.status,
            "source": self.source,
            "registry_name": self.registry_name,
        }


def _parse_date(value: object) -> _dt.date | None:
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, str):
        match = re.match(r"(\d{4})-(\d{2})-(\d{2})", value.strip())
        if match:
            try:
                return _dt.date(*(int(part) for part in match.groups()))
            except ValueError:
                return None
    return None


def _fetch_opencorporates(company: str, key: str) -> Facts | None:
    try:
        response = httpx.get(
            OPENCORPORATES_URL,
            params={"q": company, "api_token": key},
            timeout=TIMEOUT,
            headers={"User-Agent": "OfferCheck/0.1"},
        )
        response.raise_for_status()
        companies = (response.json().get("results") or {}).get("companies") or []
        if not companies:
            return None
        record = companies[0].get("company") or {}
        return Facts(
            incorporation_date=_parse_date(record.get("incorporation_date")),
            status=record.get("company_status"),
            source="opencorporates",
            registry_name=record.get("name"),
        )
    except Exception:
        return None


def gather_facts(
    company: str,
    provided_date: str | None = None,
    provided_status: str | None = None,
) -> Facts:
    """Prefer host-provided facts; fall back to OpenCorporates when a key exists."""
    if provided_date or provided_status:
        return Facts(
            incorporation_date=_parse_date(provided_date),
            status=provided_status,
            source="provided",
        )

    key = os.environ.get("OPENCORPORATES_KEY")
    if not key:
        return Facts()
    return _fetch_opencorporates(company, key) or Facts()


def incorporation_age(facts: Facts) -> CheckResult:
    if facts.status and any(word in facts.status.lower() for word in STUCK_OFF_STATUSES):
        return finding(
            "incorporation_age",
            "high",
            f'The company is registered as "{facts.status}" — it is not trading.',
        )

    if facts.incorporation_date is None:
        return unverified(
            "incorporation_age",
            "no incorporation date available; set OPENCORPORATES_KEY or pass one in",
        )

    age_days = (_dt.date.today() - facts.incorporation_date).days
    if age_days < 0:
        return unverified("incorporation_age", "the incorporation date is in the future")
    if age_days < NEW_COMPANY_DAYS:
        return finding(
            "incorporation_age",
            "medium",
            f"The company was incorporated {age_days} days ago, under six months.",
        )
    return clear(
        "incorporation_age",
        f"The company has been registered for about {age_days // 365} years.",
    )


def _plausible_headcount(age_years: float) -> int:
    if age_years < 1:
        return 150
    if age_years < 2:
        return 400
    if age_years < 5:
        return 2_000
    return 100_000


def claim_consistency(
    claimed_years: float | None,
    claimed_employees: int | None,
    facts: Facts,
) -> CheckResult:
    if facts.incorporation_date is None:
        return unverified(
            "claim_consistency", "no incorporation date to compare the claims against"
        )
    if claimed_years is None and claimed_employees is None:
        return unverified("claim_consistency", "the offer makes no age or size claim")

    age_years = (_dt.date.today() - facts.incorporation_date).days / 365.25

    if claimed_years is not None and claimed_years > age_years + 0.5:
        return finding(
            "claim_consistency",
            "medium",
            f"The offer claims {claimed_years:g} years in business, but the company "
            f"was registered {age_years:.1f} years ago.",
        )

    if claimed_employees is not None:
        ceiling = _plausible_headcount(age_years)
        if claimed_employees > ceiling:
            return finding(
                "claim_consistency",
                "medium",
                f"The offer claims {claimed_employees:,} employees, which is "
                f"implausible for a company registered {age_years:.1f} years ago.",
            )

    return clear(
        "claim_consistency",
        "The age and size claims are consistent with the registry date.",
    )


def funding_presence(evidence: str | None) -> CheckResult:
    if evidence and evidence.strip():
        snippet = re.sub(r"\s+", " ", evidence).strip()[:120]
        return clear("funding_presence", f"Funding or investor coverage found: {snippet}")
    return unverified(
        "funding_presence",
        "no funding data available; being unfunded is not a risk signal",
    )


def gather_xray(
    company: str,
    claimed_years: float | None = None,
    claimed_employees: int | None = None,
    incorporation_date: str | None = None,
    incorporation_status: str | None = None,
    funding_evidence: str | None = None,
) -> tuple[list[CheckResult], Facts]:
    facts = gather_facts(company, incorporation_date, incorporation_status)
    results = [
        incorporation_age(facts),
        claim_consistency(claimed_years, claimed_employees, facts),
        funding_presence(funding_evidence),
    ]
    return results, facts
