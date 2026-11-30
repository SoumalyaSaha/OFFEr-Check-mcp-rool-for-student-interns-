"""Backward-compatible import surface for the voting engine.

The implementation lives in ``offercheck.core.voting``.
"""

from __future__ import annotations

from .core.voting import *  # noqa: F401,F403
from .core.voting import BANDS, DISCLAIMER, GROUPS, VERDICT_LABELS, Verdict, score_offer, vote
