"""Pure-Python core: checks, voting, verdict, scoring, report, extraction.

Nothing in this package imports MCP or web code.
"""

from __future__ import annotations

from .analyze import analyze
from .extraction import OfferFacts, extract_facts, sanitize_facts
from .voting import DISCLAIMER, Verdict, score_offer, vote

__all__ = [
    "DISCLAIMER", "Verdict", "score_offer", "vote",
    "analyze", "OfferFacts", "extract_facts", "sanitize_facts",
]
