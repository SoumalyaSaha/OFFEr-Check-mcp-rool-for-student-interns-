"""Deterministic conclusion templates. No model, no network."""

from __future__ import annotations

import pytest

from offercheck.scoring import score_offer


def c(name, triggered=False, severity="low", verified=True, reason="reason"):
    return {
        "name": name,
        "triggered": triggered,
        "severity": severity,
        "reason": reason,
        "verified": verified,
    }


CLEAN = [c(n) for n in (
    "fee_request", "refund_hook", "credential_request",
    "free_email_provider", "mx_records", "domain_age", "lookalike_domain",
    "site_reachable", "site_identity", "careers_page", "role_listed",
    "urgency", "no_interview", "unrealistic_pay", "chat_only_contact", "guaranteed_job",
)]


def test_likely_scam_conclusion_uses_top_flag():
    findings = [
        c("fee_request", True, "high", reason="Asks for an OTP or bank details."),
        c("lookalike_domain", True, "high", reason="The sender domain imitates the company."),
    ]
    result = score_offer(findings)
    assert result["verdict"] == "Likely Scam"
    assert result["conclusion"].startswith("Don't pay, don't share documents, and don't reply.")
    assert "asks for an otp or bank details" in result["conclusion"]


def test_suspicious_conclusion():
    findings = CLEAN + [c("free_email_provider", True, "medium")]
    result = score_offer(findings)
    assert result["verdict"] == "Suspicious"
    assert result["conclusion"] == (
        "Don't pay or share anything yet. Verify the sender and company first."
    )


def test_looks_ok_conclusion_never_claims_certainty():
    result = score_offer(CLEAN)
    assert result["verdict"] == "Looks OK"
    assert result["conclusion"] == (
        "No major warning signs found, but verify the sender and company before sharing documents."
    )


def test_not_enough_data_conclusion():
    result = score_offer([])
    assert result["verdict"] == "Not enough data"
    assert result["conclusion"] == (
        "We couldn't verify enough to give a verdict. "
        "Check the company's official site before you go further. Sender was not checked."
    )


def test_identity_abstain_is_appended():
    findings = [c("site_reachable"), c("careers_page"), c("urgency")]
    result = score_offer(findings)
    assert result["conclusion"].endswith("Sender was not checked.")


@pytest.mark.parametrize(
    "findings",
    [
        [c("fee_request", True, "high")],
        CLEAN + [c("free_email_provider", True, "medium")],
        CLEAN,
        [],
    ],
)
def test_conclusion_is_at_most_25_words(findings):
    assert len(score_offer(findings)["conclusion"].split()) <= 25


@pytest.mark.parametrize("banned", ["safe", "genuine", "approved", "legit"])
@pytest.mark.parametrize(
    "findings",
    [[c("fee_request", True, "high")], CLEAN + [c("urgency", True, "medium")], CLEAN, []],
)
def test_banned_words_are_absent_from_conclusion(findings, banned):
    assert banned not in score_offer(findings)["conclusion"].lower()


def test_mcp_report_text_ends_with_conclusion():
    result = score_offer(CLEAN)
    assert result["report_text"].splitlines()[-1] == result["conclusion"]
    assert result["report_text"].splitlines()[0] == result["text_meter"]
