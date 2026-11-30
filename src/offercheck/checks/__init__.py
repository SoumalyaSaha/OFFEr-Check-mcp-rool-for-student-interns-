"""Backward-compatible import surface for the original check modules.

The implementations live in ``offercheck.core.checks``. These aliases keep
existing imports and monkeypatch targets working unchanged.
"""

from __future__ import annotations

import sys as _sys

from ..core.checks import domain as _domain
from ..core.checks import email as _email
from ..core.checks import models as _models
from ..core.checks import network as _network
from ..core.checks import search as _search
from ..core.checks import text as _text
from ..core.checks import xray as _xray

_MODULES = {
    "domain": _domain,
    "email": _email,
    "models": _models,
    "network": _network,
    "search": _search,
    "text": _text,
    "xray": _xray,
}
for _name, _module in _MODULES.items():
    globals()[_name] = _module
    _sys.modules[f"{__name__}.{_name}"] = _module

from ..core.checks import (  # noqa: E402
    CheckResult,
    check_domain,
    check_email,
    clear,
    finding,
    gather_xray,
    scan_text,
    search_presence,
    unverified,
)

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
    *_MODULES.keys(),
]
