"""Regex extraction and the editable facts card. No network, no model."""

from __future__ import annotations

import json

from offercheck.core.extraction import OfferFacts, extract_facts, sanitize_facts

SCAM = (
    "Dear Candidate, Congratulations! You are selected for Data Entry Executive "
    "(Work From Home). Salary 85000 per month. To confirm your seat, pay a "
    "refundable registration fee of Rs 1500 within 24 hours. Send your Aadhaar "
    "number 2345 6789 0123 and card 4111-1111-1111-1111 to HR on WhatsApp only. "
    "Contact hr@acme-careers.co. No interview required."
)

CLEAN = (
    "Hi, thank you for applying to Acme Robotics. We would like to invite you for "
    "a 45-minute technical interview. The role is Backend Intern, based in Pune, "
    "with a stipend of Rs 25,000 per month. Reply to confirm. "
    "Priya, Talent Team, Priya@acme-robotics.com"
)


def test_extracts_the_core_facts():
    facts = extract_facts(CLEAN)
    assert facts.company == "Acme Robotics"
    assert facts.sender_email == "Priya@acme-robotics.com"
    assert facts.domain == "acme-robotics.com"
    assert facts.role == "Backend Intern"
    assert facts.salary == "INR 25000 per month"


def test_fee_words_are_extracted_from_a_scam_offer():
    facts = extract_facts(SCAM)
    assert facts.fee_words and "fee" in facts.fee_words.lower()
    assert facts.sender_email == "hr@acme-careers.co"


def test_id_like_numbers_are_never_echoed():
    dumped = json.dumps(extract_facts(SCAM).to_dict())
    for fragment in ("2345", "6789", "0123", "4111"):
        assert fragment not in dumped


def test_free_mail_does_not_become_the_company_domain():
    facts = extract_facts("Apply to Acme Robotics. Mail hr@gmail.com for details.")
    assert facts.domain is None
    assert facts.company == "Acme Robotics"


def test_user_typed_overrides_win():
    facts = extract_facts(CLEAN, {"company": "Real Name", "role": "SWE Intern"})
    assert facts.company == "Real Name"
    assert facts.role == "SWE Intern"


def test_empty_text_is_safe():
    facts = extract_facts("")
    assert isinstance(facts, OfferFacts)
    assert all(value is None for value in facts.to_dict().values())


def test_sanitize_facts_drops_secret_keys():
    clean = sanitize_facts({"company": "Acme", "aadhaar": "123", "card_number": "4111"})
    assert clean == {"company": "Acme"}


def test_claims_are_parsed_as_numbers():
    facts = extract_facts("Acme has 450 employees and 5 years of experience.")
    assert facts.claimed_employees == 450
    assert facts.claimed_years == 5.0
