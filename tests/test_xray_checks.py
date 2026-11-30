"""Company X-ray tests: registry facts, claim consistency, funding absence."""

from __future__ import annotations

import datetime as dt

from offercheck.checks import xray as xray_mod
from offercheck.scoring import score_offer

TODAY = dt.date.today()


def by_name(checks):
    return {c.name: c for c in checks}


def test_struck_off_company_is_a_hard_fact():
    checks, facts = xray_mod.gather_xray(
        "Ghost Exports Ltd",
        incorporation_date="2015-01-01",
        incorporation_status="Struck Off",
    )
    age = by_name(checks)["incorporation_age"]
    assert age.triggered is True
    assert age.severity == "high"
    assert facts.source == "provided"


def test_nine_day_old_company_claiming_five_years():
    fresh = (TODAY - dt.timedelta(days=9)).isoformat()
    checks, _ = xray_mod.gather_xray(
        "Nova Recruiters", claimed_years=5, incorporation_date=fresh
    )
    result = by_name(checks)["claim_consistency"]
    assert result.triggered is True
    assert result.severity == "medium"
    assert "5 years" in result.reason


def test_small_unfunded_company_is_never_flagged():
    old = (TODAY - dt.timedelta(days=365 * 8)).isoformat()
    checks, _ = xray_mod.gather_xray("Tiny Studio", incorporation_date=old)

    assert not any(c.triggered for c in checks)
    funding = by_name(checks)["funding_presence"]
    assert funding.triggered is False
    assert funding.verified is False


def test_registry_lookup_failure_is_unverified_never_a_flag(monkeypatch):
    monkeypatch.setenv("OPENCORPORATES_KEY", "not-a-real-key")
    monkeypatch.setattr(xray_mod, "_fetch_opencorporates", lambda *a, **k: None)

    checks, _ = xray_mod.gather_xray("Nobody Holdings", claimed_years=10)

    assert not any(c.triggered for c in checks)
    assert by_name(checks)["incorporation_age"].verified is False


def test_xray_ok_alone_cannot_produce_looks_ok():
    old = (TODAY - dt.timedelta(days=365 * 8)).isoformat()
    checks, _ = xray_mod.gather_xray("Tiny Studio", incorporation_date=old)
    result = score_offer([c.to_dict() for c in checks])
    assert result["verdict"] != "Looks OK"
