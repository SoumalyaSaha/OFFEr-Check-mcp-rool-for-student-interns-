"""The one shape every check returns.

These are *data* models (Pydantic), not machine-learning models. No weights, no
training, no API calls — just a validated struct so the host model always gets
the same five keys back, and so ``score_offer`` can trust its input.

``pydantic`` arrives as a dependency of ``mcp``; we do not add it ourselves.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Severity = Literal["high", "medium", "low"]

# Risk contribution per triggered check. Tuned in step 6 against the fixtures.
SEVERITY_WEIGHT: dict[str, int] = {"high": 30, "medium": 15, "low": 5}
SEVERITY_RANK: dict[str, int] = {"high": 0, "medium": 1, "low": 2}

UNVERIFIED = "could not verify"


class CheckResult(BaseModel):
    """One risk signal, or one check that ran clean, or one that failed."""

    name: str
    triggered: bool
    severity: Severity = "low"
    reason: str
    verified: bool = True

    def to_dict(self) -> dict:
        return self.model_dump()


def finding(name: str, severity: Severity, reason: str) -> CheckResult:
    """A check that ran and found something."""
    return CheckResult(
        name=name, triggered=True, severity=severity, reason=reason, verified=True
    )


def clear(name: str, reason: str, severity: Severity = "low") -> CheckResult:
    """A check that ran and found nothing. Counts as a passed check."""
    return CheckResult(
        name=name, triggered=False, severity=severity, reason=reason, verified=True
    )


def unverified(name: str, reason: str = UNVERIFIED) -> CheckResult:
    """A check that could not run. Never a crash, never a silent pass."""
    return CheckResult(name=name, triggered=False, reason=reason, verified=False)
