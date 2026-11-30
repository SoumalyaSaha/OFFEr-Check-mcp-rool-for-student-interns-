"""Regex extraction of offer facts, plus the user-editable fact card.

No model is involved. Only the fields the report needs are pulled out, and
ID-like or card/account-like numbers are never copied into the result.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, fields

__all__ = ["OfferFacts", "extract_facts", "sanitize_facts"]

FREE_MAIL = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "outlook.com",
    "hotmail.com", "live.com", "icloud.com", "proton.me", "protonmail.com",
    "aol.com", "msn.com", "rediffmail.com",
}

_ID_LIKE = re.compile(r"(?:\d[\s-]*){9,}")
_CARD_LIKE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b", re.I)
URL_RE = re.compile(r"\b(?:https?://)?(?:www\.)?([\w-]+(?:\.[\w-]+)+)\b", re.I)
SALARY_RE = re.compile(
    r"(?:rs\.?|inr|₹)\s?(\d[\d,]*(?:\.\d+)?)\s*(?:per\s+month|/\s*month|a\s+month|per\s+annum|/\s*year)?",
    re.I,
)
YEARS_RE = re.compile(
    r"(\d{1,2})\s*\+?\s*years?\s+(?:of\s+)?(?:experience|in business|old|of operation)", re.I
)
HEADCOUNT_RE = re.compile(r"(\d[\d,]*)\s*\+?\s*(?:employees|people|staff|team members)", re.I)
ROLE_RE = re.compile(
    r"(?:[Rr]ole|[Pp]osition|[Pp]ost)\s*(?:is|of|for|:)\s*"
    r"([A-Z][\w&/-]*(?:\s+[A-Z][\w&/-]*){0,3})",
)
JOINING_RE = re.compile(r"(?:joining|hired|appointed|selected)\s+as\s+([A-Z][\w&/-]*(?:\s+[A-Z][\w&/-]*){0,3})")
FEE_RE = re.compile(
    r"([A-Za-z]+\s+(?:fee|deposit|charge|payment))|"
    r"\b(?:registration|processing|security|training|placement|joining)\s+(?:fee|deposit)\b",
    re.I,
)

COMPANY_STOP = {
    "the", "this", "that", "your", "our", "dear", "candidate", "congratulations",
    "hr", "team", "talent", "recruitment", "internship", "job", "offer", "role",
    "salary", "stipend", "please", "we", "you", "at", "from", "for", "with",
}


@dataclass
class OfferFacts:
    company: str | None = None
    sender_email: str | None = None
    domain: str | None = None
    role: str | None = None
    salary: str | None = None
    claimed_years: float | None = None
    claimed_employees: int | None = None
    fee_words: str | None = None

    def to_dict(self, include_empty: bool = True) -> dict:
        data = asdict(self)
        if include_empty:
            return data
        return {key: value for key, value in data.items() if value not in (None, "", [])}


def sanitize_facts(data: dict) -> dict:
    """Drop secret-looking keys and redact long number runs from any value."""
    banned = {"aadhaar", "aadhar", "pan", "passport", "card", "account", "cvv", "otp", "pin"}
    clean: dict = {}
    for key, value in data.items():
        tokens = set(re.split(r"[^a-z0-9]+", key.lower()))
        if tokens & banned:
            continue
        if isinstance(value, str):
            value = _CARD_LIKE.sub("[redacted]", value)
            value = _ID_LIKE.sub("[redacted]", value)
        clean[key] = value
    return clean


def _company(text: str, email_domain: str | None) -> str | None:
    for pattern in (
        r"\b([A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*){0,3}\s+(?:Technologies|Solutions|Robotics|Labs|Systems|Studio|Infotech|Software))\b",
        r"\b(?:at|from|with|regarding|joining)\s+([A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*){0,2})\b",
        r"\b([A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*){0,2}\s+(?:Pvt\.?\s*)?Ltd\.?|LLP|Inc\.?)\b",
    ):
        match = re.search(pattern, text)
        if match:
            candidate = match.group(1).strip()
            words = [w for w in candidate.split() if w.lower() not in COMPANY_STOP]
            if words:
                return " ".join(words)
    if email_domain and email_domain not in FREE_MAIL:
        return email_domain.split(".")[0].replace("-", " ").title()
    return None


def _domain(text: str, email_domain: str | None) -> str | None:
    for match in URL_RE.finditer(text):
        host = match.group(1).lower()
        if host not in FREE_MAIL and "." in host:
            return host
    if email_domain and email_domain not in FREE_MAIL:
        return email_domain.lower()
    return None


def extract_facts(text: str, overrides: dict | None = None) -> OfferFacts:
    """Pull the report facts out of raw offer text; overrides always win."""
    raw = text or ""
    email_match = EMAIL_RE.search(raw)
    sender_email = email_match.group(0) if email_match else None
    email_domain = sender_email.split("@")[-1].lower() if sender_email else None

    salary_match = SALARY_RE.search(raw)
    salary = None
    if salary_match:
        amount = salary_match.group(1).replace(",", "")
        period = (salary_match.group(0) or "").lower()
        if "month" in period:
            salary = f"INR {amount} per month"
        elif "year" in period or "annum" in period:
            salary = f"INR {amount} per annum"

    role_match = ROLE_RE.search(raw) or JOINING_RE.search(raw)
    years_match = YEARS_RE.search(raw)
    headcount_match = HEADCOUNT_RE.search(raw)
    fee_match = FEE_RE.search(raw)

    facts = OfferFacts(
        company=_company(raw, email_domain),
        sender_email=sender_email,
        domain=_domain(raw, email_domain),
        role=role_match.group(1).strip() if role_match else None,
        salary=salary,
        claimed_years=float(years_match.group(1)) if years_match else None,
        claimed_employees=int(headcount_match.group(1).replace(",", "")) if headcount_match else None,
        fee_words=fee_match.group(0).strip() if fee_match else None,
    )

    data = sanitize_facts(facts.to_dict())
    for key, value in (overrides or {}).items():
        if key in OfferFacts.__dataclass_fields__:
            data[key] = value
    return OfferFacts(**sanitize_facts(data))
