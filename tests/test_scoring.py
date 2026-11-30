"""Voting-engine tests. Pure functions, no network."""

from __future__ import annotations

import pytest

from offercheck.scoring import BANDS, DISCLAIMER, Verdict, score_offer


def check(name, triggered=False, severity="low", verified=True, reason="reason"):
    return {
        "name": name,
        "triggered": triggered,
        "severity": severity,
        "reason": reason,
        "verified": verified,
    }


def clean(names):
    return [check(n) for n in names]


MONEY = ["fee_request", "refund_hook", "credential_request"]
IDENTITY = ["free_email_provider", "mx_records", "domain_age", "lookalike_domain"]
FOOTPRINT = ["site_reachable", "site_identity", "careers_page", "role_listed"]
QUALITY = ["urgency", "no_interview", "unrealistic_pay", "chat_only_contact", "guaranteed_job"]
XRAY = ["incorporation_age", "claim_consistency", "funding_presence"]


def band_of(label: str) -> tuple[int, int] | None:
    for verdict, bounds in BANDS.items():
        if label == {
            Verdict.LIKELY_SCAM: "Likely Scam",
            Verdict.SUSPICIOUS: "Suspicious",
            Verdict.LOOKS_OK: "Looks OK",
        }[verdict]:
            return bounds
    return None


def test_real_company_with_gmail_recruiter_is_suspicious():
    """The impersonation case: clean site, free-mail sender, clean text."""
    findings = clean(MONEY + QUALITY + FOOTPRINT)
    findings += clean(["mx_records", "domain_age", "lookalike_domain"])
    findings.append(check("free_email_provider", True, "medium"))

    result = score_offer(findings, "acme.com")
    assert result["verdict"] == "Suspicious"
    assert result["votes"]["identity"] == "risky"


def test_two_risky_groups_is_suspicious():
    findings = clean(MONEY + FOOTPRINT)
    findings += clean(["mx_records", "domain_age", "lookalike_domain"])
    findings.append(check("free_email_provider", True, "medium"))  # identity risky
    findings += clean(QUALITY[1:])
    findings.append(check("urgency", True, "medium"))  # quality risky

    result = score_offer(findings, "acme.com")
    assert result["tally"] == "2 of 4 groups flagged this"
    assert result["verdict"] == "Suspicious"


def test_fee_veto_beats_an_otherwise_clean_company():
    findings = clean(MONEY[1:] + IDENTITY + FOOTPRINT + QUALITY)
    findings.append(check("fee_request", True, "high"))

    result = score_offer(findings, "acme.com")
    assert result["votes"]["money"] == "scam"
    assert result["verdict"] == "Suspicious"  # one scam vote, vetoed
    assert result["trust_score"] <= 65


def test_fee_plus_a_second_scam_group_is_likely_scam():
    findings = clean(MONEY[1:] + FOOTPRINT + QUALITY)
    findings.append(check("fee_request", True, "high"))
    findings += clean(["mx_records", "domain_age"])
    findings.append(check("lookalike_domain", True, "high"))
    findings.append(check("free_email_provider", True, "medium"))

    result = score_offer(findings, "acme.com")
    assert result["verdict"] == "Likely Scam"


def test_all_scam_is_likely_scam():
    findings = [
        check("fee_request", True, "high"),
        check("credential_request", True, "high"),
        check("lookalike_domain", True, "high"),
        check("site_reachable", True, "high"),
        check("no_interview", True, "high"),
        check("incorporation_age", True, "high"),
    ]
    assert score_offer(findings)["verdict"] == "Likely Scam"


def test_all_ok_is_looks_ok():
    result = score_offer(clean(MONEY + IDENTITY + FOOTPRINT + QUALITY + XRAY))
    assert result["verdict"] == "Looks OK"
    assert result["tally"] == "0 of 5 groups flagged this"


def test_tally_denominator_counts_only_groups_that_voted():
    findings = clean(FOOTPRINT + QUALITY)
    findings.append(check("urgency", True, "medium"))
    result = score_offer(findings)
    assert result["tally"] == "1 of 2 groups flagged this"
    assert result["votes"]["money"] == "abstain"
    assert result["votes"]["identity"] == "abstain"


def test_footprint_alone_is_not_enough_data_not_a_verdict():
    result = score_offer(clean(FOOTPRINT))
    assert result["verdict"] == "Not enough data"


def test_all_abstain_gives_not_enough_data_and_score_50():
    findings = [check("fee_request", False, verified=False)]
    result = score_offer(findings)
    assert result["verdict"] == "Not enough data"
    assert result["trust_score"] == 50


def test_duplicate_check_name_is_counted_once():
    duplicate = check("domain_age", True, "medium")
    result = score_offer([duplicate, dict(duplicate)])
    assert len(result["flags"]) == 1
    assert result["votes"]["identity"] == "risky"


def test_verdict_enum_is_ordered():
    assert Verdict.LIKELY_SCAM < Verdict.SUSPICIOUS < Verdict.LOOKS_OK


@pytest.mark.parametrize(
    "findings",
    [
        [check("fee_request", True, "high")],
        [check("urgency", True, "medium"), check("unrealistic_pay", True, "medium")],
        clean(MONEY + IDENTITY + FOOTPRINT + QUALITY),
        [check("lookalike_domain", True, "high"), check("no_interview", True, "medium")],
    ],
)
def test_score_always_sits_inside_its_verdict_band(findings):
    result = score_offer(findings)
    bounds = band_of(result["verdict"])
    if bounds is None:  # "Not enough data" has no band
        assert result["trust_score"] == 50
    else:
        assert bounds[0] <= result["trust_score"] <= bounds[1]


def test_disclaimer_is_always_present():
    for findings in ([], [check("fee_request", True, "high")], clean(MONEY + IDENTITY)):
        assert score_offer(findings)["disclaimer"] == DISCLAIMER


def test_identity_abstain_is_reported_in_the_summary():
    result = score_offer(clean(FOOTPRINT + QUALITY))
    assert "Sender not checked" in result["summary"]


def test_unknown_check_names_cannot_flip_the_verdict():
    findings = clean(MONEY + IDENTITY + FOOTPRINT + QUALITY)
    findings.append(check("some_future_check", True, "high"))
    assert score_offer(findings)["verdict"] == "Looks OK"
