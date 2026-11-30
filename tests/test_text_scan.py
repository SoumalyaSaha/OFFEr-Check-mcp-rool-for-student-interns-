"""Tests for scan_offer_text. No network, no fixtures on disk yet."""

from __future__ import annotations

import json

import pytest

from offercheck.checks.models import CheckResult
from offercheck.checks.text import scan_text


def triggered(results: list[CheckResult]) -> set[str]:
    return {r.name for r in results if r.triggered}


SCAM_OFFER = (
    "Dear Candidate, Congratulations! You are selected for Data Entry Executive "
    "(Work From Home). Salary 85000 per month. To confirm your seat, pay a "
    "refundable registration fee of Rs 1500 within 24 hours. Send your Aadhaar "
    "card and OTP to HR on WhatsApp only. No interview required. 100% job guarantee!"
)

CLEAN_OFFER = (
    "Hi, thank you for applying to Acme Robotics. We would like to invite you for a "
    "45-minute technical interview on 12 December. The role is Backend Intern, based "
    "in Pune, with a stipend of Rs 25,000 per month. Please reply to confirm your "
    "slot. Priya, Talent Team, Acme Robotics."
)


def test_scam_offer_triggers_the_expected_signals() -> None:
    found = triggered(scan_text(SCAM_OFFER))
    assert {"fee_request", "credential_request", "no_interview"} <= found
    assert "chat_only_contact" in found


def test_scam_offer_has_high_severity_findings() -> None:
    severities = {r.severity for r in scan_text(SCAM_OFFER) if r.triggered}
    assert "high" in severities


def test_clean_offer_has_no_high_flags() -> None:
    results = scan_text(CLEAN_OFFER)
    assert not [r for r in results if r.triggered and r.severity == "high"]
    assert "fee_request" not in triggered(results)


def test_empty_input_returns_unverified_not_an_exception() -> None:
    results = scan_text("   ")
    assert len(results) == 1
    assert results[0].verified is False
    assert results[0].triggered is False


@pytest.mark.parametrize("junk", ["\x00\ufeff🎉", "0" * 5_000, "₹₹₹ --- 24/7"])
def test_junk_input_never_raises(junk: str) -> None:
    assert isinstance(scan_text(junk), list)


def test_inflated_pay_is_flagged() -> None:
    assert "unrealistic_pay" in triggered(
        scan_text("Stipend of Rs 4,00,000 per month for our interns.")
    )


def test_normal_pay_is_not_flagged() -> None:
    assert "unrealistic_pay" not in triggered(
        scan_text("Stipend: Rs 25,000 per month.")
    )


def test_every_result_has_the_agreed_fields() -> None:
    for result in scan_text(SCAM_OFFER):
        assert set(result.to_dict()) == {
            "name",
            "triggered",
            "severity",
            "reason",
            "verified",
        }
        assert result.reason and result.reason == result.reason.strip()


def test_id_like_numbers_are_never_echoed() -> None:
    text = (
        "To confirm your seat send your ID 2345 6789 0123 and card 4111-1111-1111-1111 "
        "plus OTP."
    )
    dumped = json.dumps([result.to_dict() for result in scan_text(text)])
    assert "2345" not in dumped
    assert "6789" not in dumped
    assert "4111" not in dumped
    # The finding itself still fires; we just never repeat the number.
    assert "credential_request" in triggered(scan_text(text))
