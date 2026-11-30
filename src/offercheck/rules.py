"""Detection rules for ``scan_offer_text``.

Everything tunable lives in this file: add a rule, reword a reason, widen a
pattern. No logic elsewhere needs to change.

Patterns are Python regexes matched case-insensitively against the raw text the
host model extracted. Keep them narrow — a pattern that fires on ordinary
recruiting language makes the whole tool look dumb.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str  # "high" | "medium" | "low"
    reason: str  # one line, plain English, shown when the rule fires
    clean: str  # what "passed" reads like in the report
    patterns: tuple[str, ...]


RULES: tuple[Rule, ...] = (
    Rule(
        id="fee_request",
        severity="high",
        reason="Asks for money up front to secure or keep the job.",
        clean="No fee, deposit, or kit charge was found.",
        patterns=(
            r"\b(security|caution|refundable|training)\s+deposit\b",
            r"\bregistration\s+(fee|charge|charges|amount)\b",
            r"\b(onboarding|processing|documentation|verification)\s+(fee|charge|charges)\b",
            r"\btraining\s+kit\b",
            r"\bkit\s+(charge|fee|cost)\b",
            r"\bfee\s+of\s+(?:rs\.?|inr|₹|\$)\s?[\d,]+",
            r"\bpay\s+(?:a\s+|the\s+)?(?:fee|amount|deposit|charge)\b",
        ),
    ),
    Rule(
        id="refund_hook",
        severity="medium",
        reason="Says the money is refundable — a common way to lower your guard.",
        clean="No refund-promise wording was found.",
        patterns=(
            r"\brefundable\s+(?:fee|deposit|amount|charge)\b",
            r"\brefund(?:ed)?\s+(?:after|once|when|within)\b",
            r"\bmoney[\s-]?back\s+guarantee\b",
        ),
    ),
    Rule(
        id="urgency",
        severity="medium",
        reason="Creates artificial time pressure to pay or respond.",
        clean="No payment deadline or artificial time pressure was found.",
        patterns=(
            r"\b(?:pay|transfer|deposit|send)\b[^.\n]{0,60}\b(?:within|before|in)\b"
            r"[^.\n]{0,12}\b(?:12|24|48)\s*(?:hours?|hrs?)\b",
            r"\boffer\s+(?:expires|will\s+expire|closes)\b[^.\n]{0,30}"
            r"\b(?:today|tonight|in\s+\d+\s*(?:hours?|hrs?))\b",
            r"\b(?:immediate|urgent)\s+(?:payment|transfer)\b",
        ),
    ),
    Rule(
        id="no_interview",
        severity="medium",
        reason="Promises the job with no interview or selection process.",
        clean="An interview or selection process is mentioned.",
        patterns=(
            r"\bno\s+interview\b",
            r"\bwithout\s+(?:an?\s+)?interview\b",
            r"\bno\s+(?:technical\s+)?rounds?\b",
        ),
    ),
    Rule(
        id="credential_request",
        severity="high",
        reason="Asks for an OTP, PIN, CVV, bank details, or password.",
        clean="No OTP, PIN, or banking credentials were requested.",
        patterns=(
            r"\b(?:otp|one[\s-]?time\s+password)\b",
            r"\b(?:cvv|card\s+number|atm\s+pin|upi\s+pin)\b",
            r"\bnet\s?banking\s+(?:login|credentials|password|id)\b",
            r"\b(?:account|card)\s+(?:number|details)\b",
            r"\b(?:share|send|provide)\s+(?:your\s+)?(?:password|pin|otp)\b",
        ),
    ),
    Rule(
        id="chat_only_contact",
        severity="medium",
        reason="Moves the conversation to WhatsApp or Telegram only.",
        clean="No WhatsApp- or Telegram-only contact instruction was found.",
        patterns=(
            r"\bcontact\s+(?:us\s+)?(?:only\s+)?(?:on|via)\s+(?:whatsapp|telegram)\b",
            r"\b(?:whatsapp|telegram)\s+(?:only|number|group)\b",
            r"\bjoin\s+(?:our|the)\s+(?:whatsapp|telegram)\s+group\b",
        ),
    ),
    Rule(
        id="guaranteed_job",
        severity="medium",
        reason="Guarantees a job or placement — real employers do not.",
        clean="No guaranteed-job language was found.",
        patterns=(
            r"\b100\s?%\s+(?:job\s+)?(?:guarantee|guaranteed|placement)\b",
            r"\bguaranteed\s+(?:job|placement|selection|internship)\b",
        ),
    ),
)

# Pay thresholds for the numeric "unrealistic fresher salary" check.
# Monthly matches how scam messages advertise; annual catches LPA phrasing.
# Tune here — this is the most subjective number in the project.
FRESHER_MONTHLY_CEILING_INR = 150_000
FRESHER_ANNUAL_CEILING_INR = 1_800_000
