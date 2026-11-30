"""Verdict vocabulary, bands, meter and deterministic conclusion.

The ordered enum is the single source of truth for every cap and clamp; no
code compares verdict strings.
"""

from __future__ import annotations

from .voting import (
    BANDS,
    GROUPS,
    GROUP_LABELS,
    VERDICT_LABELS,
    VETO_CHECKS,
    DISCLAIMER,
    Verdict,
    _clamp,
    _conclusion,
    _group,
    _limit_words,
    _meter,
    vote,
)

__all__ = [
    "BANDS",
    "GROUPS",
    "GROUP_LABELS",
    "VERDICT_LABELS",
    "VETO_CHECKS",
    "DISCLAIMER",
    "Verdict",
    "vote",
]
