"""STEP I: in-memory live store, scrubbed sharing, localhost-only server."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest

from offercheck.interfaces import live
from offercheck.interfaces import mcp_server


def report(**extra):
    base = {
        "trust_score": 65,
        "verdict": "Suspicious",
        "conclusion": "Don't pay or share anything yet.",
        "votes": {"money": "scam"},
        "tally": "1 of 1 groups flagged this",
        "flags": [],
        "passed_checks": [],
        "unverified_checks": [],
        "sources_checked": ["example.com"],
        "verify_links": [{"label": "MCA21", "url": "https://www.mca.gov.in/"}],
        "disclaimer": "OfferCheck flags risk signals. It cannot certify an offer as genuine.",
    }
    base.update(extra)
    return base


@pytest.fixture(autouse=True)
def reset():
    live.clear()
    live.stop_live_server()
    yield
    live.clear()
    live.stop_live_server()


def test_server_binds_only_to_127_0_0_1(monkeypatch):
    import uvicorn

    captured = {}

    class FakeConfig:
        def __init__(self, app, **kwargs):
            captured.update(kwargs)

    class FakeServer:
        def __init__(self, config):
            self.started = True
            self.should_exit = False

        def run(self):
            return None

    monkeypatch.setattr(uvicorn, "Config", FakeConfig)
    monkeypatch.setattr(uvicorn, "Server", FakeServer)
    monkeypatch.setattr(live, "_free_port", lambda: 45678)

    url = live.ensure_live_server()
    assert captured["host"] == "127.0.0.1"
    assert "0.0.0.0" not in (url or "")
    assert url == "http://127.0.0.1:45678"


def test_ttl_expiry(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(live.time, "monotonic", lambda: clock["now"])

    report_id = live.add_report(report())
    assert live.get_report(report_id) is not None

    clock["now"] = 1000.0 + live.TTL_SECONDS + 1
    assert live.get_report(report_id) is None


def test_twenty_report_cap():
    ids = [live.add_report(report(trust_score=n)) for n in range(25)]
    recent = live.recent_reports()
    assert len(recent) == live.STORE_MAX == 20
    assert recent[0]["id"] == ids[5]
    assert recent[-1]["id"] == ids[-1]


def test_no_files_written():
    source = Path(live.__file__).read_text(encoding="utf-8")
    assert "open(" not in source
    assert "write_text" not in source
    assert "Path" not in source or "write" not in source.lower()


def test_shared_report_is_scrubbed():
    secret = "hr@example.com"
    marker = "SECRET_OFFER_TEXT_MARKER"
    public = live.to_public_report(
        report(
            raw_text=marker,
            text=marker,
            facts_used={"sender_email": secret, "company": "Acme", "card_number": "4111"},
            flags=[{"name": "x", "severity": "high", "reason": "saw 2345 6789 0123"}],
        )
    )
    dumped = json.dumps(public)
    assert marker not in dumped
    assert secret not in dumped
    assert "hr@" not in dumped
    assert "4111" not in dumped
    assert "2345 6789 0123" not in dumped
    assert public["facts_used"]["sender_domain"] == "example.com"
    assert "sender_email" not in public["facts_used"]
    assert "card_number" not in public["facts_used"]
    for key in ("verdict", "trust_score", "votes", "flags", "passed_checks", "unverified_checks",
                "conclusion", "sources_checked", "verify_links", "disclaimer"):
        assert key in public


def test_hash_link_round_trips():
    public = report()
    url = live.make_share_url("http://127.0.0.1:8000", public)
    assert url.startswith("http://127.0.0.1:8000/#r=")
    token = url.split("#r=", 1)[1]
    assert live.decode_share(token) == public


def test_mcp_still_returns_text_meter_when_web_server_cannot_start(monkeypatch):
    monkeypatch.setattr(live, "ensure_live_server", lambda: None)
    monkeypatch.delenv("WEB_BASE_URL", raising=False)
    result = mcp_server.score_offer(
        [{"name": "site_reachable", "triggered": False, "severity": "low", "reason": "ok", "verified": True}]
    )
    assert result["text_meter"].startswith("Trust:")
    assert "conclusion" in result
    assert result["disclaimer"]
    assert "report_url" not in result


def test_two_reports_arrive_in_order_over_sse_queue():
    async def run():
        queue = live.subscribe()
        live.add_report(report(trust_score=1))
        live.add_report(report(trust_score=2))
        first = json.loads(await queue.get())
        second = json.loads(await queue.get())
        live.unsubscribe(queue)
        return first, second

    first, second = asyncio.run(run())
    assert first["report"]["trust_score"] == 1
    assert second["report"]["trust_score"] == 2
