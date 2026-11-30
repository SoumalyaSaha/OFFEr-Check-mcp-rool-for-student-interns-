"""Individual checks. Each one returns ``list[CheckResult]`` and never raises."""

from __future__ import annotations

from .domain import check_domain
from .email import check_email
from .models import CheckResult, clear, finding, unverified
from .search import search_presence
from .text import scan_text
from .xray import gather_xray

__all__ = [
    "CheckResult",
    "clear",
    "finding",
    "unverified",
    "scan_text",
    "check_email",
    "check_domain",
    "gather_xray",
    "search_presence",
]
