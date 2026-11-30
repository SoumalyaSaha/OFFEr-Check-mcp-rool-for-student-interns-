"""Run OfferCheck straight from a checkout, no install required.

    python server.py

This is the hackathon escape hatch. End users should install the package and
run `offercheck-mcp` (or `uvx offercheck-mcp`) instead.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from offercheck.server import main  # noqa: E402

if __name__ == "__main__":
    main()
