"""Backward-compatible import surface for the MCP server.

The implementation lives in ``offercheck.interfaces.mcp_server``. Both front
doors import the same core; neither owns any analysis logic.
"""

from __future__ import annotations

import sys as _sys

from .interfaces import mcp_server as _mcp_server

_sys.modules[__name__] = _mcp_server
