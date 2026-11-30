"""The refactor: pure core, two interfaces, compatible import surface."""

from __future__ import annotations

from pathlib import Path

import pytest

from offercheck.core.analyze import analyze
from offercheck.core.report import build_report
from offercheck.core.voting import GROUPS
from offercheck.interfaces import mcp_server


def _no_keys(monkeypatch):
    for name in ("SEARCH_PROVIDER", "SEARCH_API_KEY", "SEARCH_API_KEYS", *[f"SEARCH_API_KEY_{n}" for n in range(2, 5)]):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("OPENCORPORATES_KEY", raising=False)


def test_core_has_no_interface_imports():
    core_dir = Path(__file__).resolve().parents[1] / "src" / "offercheck" / "core"
    for path in core_dir.rglob("*.py"):
        source = path.read_text(encoding="utf-8").lower()
        assert "fastapi" not in source
        assert "mcp.server" not in source
        assert "from mcp" not in source


def test_report_has_every_contract_key():
    report = build_report([])
    for key in (
        "trust_score", "verdict", "conclusion", "votes", "tally", "xray_report",
        "flags", "passed_checks", "unverified_checks", "sources_checked",
        "facts_used", "verify_links", "text_meter", "disclaimer",
    ):
        assert key in report


def test_xray_report_has_per_group_sections():
    report = build_report([])
    assert set(report["xray_report"]) == set(GROUPS)
    for group in GROUPS:
        assert set(report["xray_report"][group]) >= {"vote", "findings", "passed", "could_not_verify"}
    assert set(report["xray_report"]["company_xray"]["card"]) == {
        "registered", "status", "funding", "headcount"
    }


def test_analyze_degrades_gracefully_with_no_facts(monkeypatch):
    _no_keys(monkeypatch)
    report = analyze()
    assert report["verdict"] == "Not enough data"
    assert report["trust_score"] == 50
    assert report["disclaimer"].startswith("OfferCheck flags risk signals")


def test_analyze_runs_checks_from_facts(monkeypatch):
    _no_keys(monkeypatch)
    report = analyze(
        text="Pay a refundable fee of Rs 1500 within 24 hours.",
        facts={"company": "Tiny Studio", "role": "Intern"},
    )
    assert report["facts_used"]["company"] == "Tiny Studio"
    assert report["votes"]["money"] == "scam"

    assert report["verdict"] in {"Suspicious", "Likely Scam", "Not enough data"}


def test_mcp_exposes_analyze_offer():
    import asyncio

    names = sorted(tool.name for tool in asyncio.run(mcp_server.mcp.list_tools()))
    assert "analyze_offer" in names
    assert "score_offer" in names
