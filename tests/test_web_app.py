"""Web interface: extract, analyze, rate limit, and zero-key degradation."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from offercheck.interfaces import web_app

MARKER = "SECRET_OFFER_MARKER_918273"


@pytest.fixture
def client():
    web_app.reset_rate_limits()
    with TestClient(web_app.app) as test_client:
        yield test_client
    web_app.reset_rate_limits()


def _no_keys(monkeypatch):
    for name in ("SEARCH_PROVIDER", "SEARCH_API_KEY", "SEARCH_API_KEYS", *[f"SEARCH_API_KEY_{n}" for n in range(2, 5)]):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("OPENCORPORATES_KEY", raising=False)


def test_index_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Got an offer?" in response.text
    assert "Tesseract" in response.text


def test_extract_returns_editable_facts(client):
    response = client.post("/extract", json={"text": "Role is Backend Intern at Acme Robotics. Rs 25,000 per month."})
    assert response.status_code == 200
    assert response.json()["facts"]["role"] == "Backend Intern"
    assert response.json()["facts"]["company"] == "Acme Robotics"


def test_extract_never_echoes_an_id_number(client):
    text = f"Send your Aadhaar 2345 6789 0123 and OTP. {MARKER}"
    dumped = client.post("/extract", json={"text": text}).text
    assert "2345" not in dumped and "6789" not in dumped and "0123" not in dumped


def test_analyze_returns_a_full_report(client, monkeypatch):
    _no_keys(monkeypatch)
    response = client.post("/analyze", json={"text": "Pay a registration fee of Rs 1500 within 24 hours."})
    assert response.status_code == 200
    report = response.json()
    for key in ("conclusion", "votes", "tally", "xray_report", "disclaimer", "sources_checked"):
        assert key in report
    assert report["votes"]["money"] == "scam"


def test_rate_limit_triggers_and_resets(client, monkeypatch):
    _no_keys(monkeypatch)
    monkeypatch.setattr(web_app, "RATE_LIMIT", 2)
    web_app.reset_rate_limits()
    for _ in range(2):
        assert client.post("/analyze", json={"text": "Hello"}).status_code == 200
    limited = client.post("/analyze", json={"text": "Hello"})
    assert limited.status_code == 429
    assert "Nothing was saved" in limited.json()["detail"]
    web_app.reset_rate_limits()
    assert client.post("/analyze", json={"text": "Hello"}).status_code == 200


def test_no_keys_means_everything_degrades_to_could_not_verify(client, monkeypatch):
    _no_keys(monkeypatch)
    report = client.post("/analyze", json={"facts": {"company": "Ghost Holdings"}}).json()
    assert report["verdict"] == "Not enough data"
    assert report["votes"]["company_xray"] == "abstain"
    assert report["votes"]["identity"] == "abstain"


def test_offer_text_is_not_written_to_disk_or_logs(client, monkeypatch, caplog):
    _no_keys(monkeypatch)
    client.post("/analyze", json={"text": MARKER})
    assert MARKER not in caplog.text
    source = (Path(__file__).resolve().parents[1] / "src" / "offercheck" / "interfaces" / "web_app.py").read_text(encoding="utf-8")
    assert "open(" not in source
    assert "write_text" not in source
