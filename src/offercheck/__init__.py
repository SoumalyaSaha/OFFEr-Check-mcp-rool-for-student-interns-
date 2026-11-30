"""OfferCheck — fake job and internship offer detection over MCP.

The server never calls an LLM and never needs an API key. The host model does
the reading and writing; OfferCheck does the live lookups and deterministic
checks.
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
