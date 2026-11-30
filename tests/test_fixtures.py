"""Eight fixed offers: the scoring must separate legit from scam."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from offercheck.core.voting import BANDS, GROUPS, score_offer

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "offers.json").read_text(encoding="utf-8")
)

CLEAN = {
    "money": ["fee_request", "refund_hook", "credential_request"],
    "identity": ["free_email_provider", "mx_records", "domain_age", "lookalike_domain", "email_address"],
    "footprint": ["site_reachable", "site_identity", "careers_page", "role_listed", "search_presence"],
    "quality": ["urgency", "no_interview", "unrealistic_pay", "chat_only_contact", "guaranteed_job"],
    "company_xray": ["incorporation_age", "claim_consistency", "funding_presence"],
}


def finding(name, triggered=False, severity="low", verified=True, reason="No issue found."):
    return {"name": name, "triggered": triggered, "severity": severity, "reason": reason, "verified": verified}


def findings_for(fixture):
    flagged = {item[0] for item in fixture["flags"]}
    unknown = set(fixture["unverified"])
    results = []
    for group in fixture["clean_groups"]:
        assert group in GROUPS
        results.extend(
            finding(name) for name in CLEAN[group] if name not in flagged and name not in unknown
        )
    results.extend(
        finding(name, True, severity, reason=reason) for name, severity, reason in fixture["flags"]
    )
    results.extend(
        finding(name, verified=False, reason="could not verify (fixture)") for name in unknown
    )
    return results


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f["id"])
def test_fixture_verdict(fixture):
    report = score_offer(findings_for(fixture))
    assert report["verdict"] in fixture["expected"], (fixture["id"], report["verdict"])
    assert report["disclaimer"]


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f["id"])
def test_fixture_score_stays_in_its_band(fixture):
    report = score_offer(findings_for(fixture))
    for verdict, (low, high) in BANDS.items():
        label = {0: "Likely Scam", 1: "Suspicious", 2: "Looks OK"}[verdict]
        if report["verdict"] == label:
            assert low <= report["trust_score"] <= high


def test_legit_and_scam_scores_separate():
    scores = {kind: [] for kind in ("legit", "scam")}
    for fixture in FIXTURES:
        scores[fixture["kind"]].append(score_offer(findings_for(fixture))["trust_score"])
    assert min(scores["legit"]) > max(scores["scam"]), scores


def test_there_are_three_legit_and_five_scam_fixtures():
    kinds = [f["kind"] for f in FIXTURES]
    assert kinds.count("legit") == 3
    assert kinds.count("scam") == 5
