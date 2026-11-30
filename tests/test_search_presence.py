"""search_presence tests. All network mocked; no provider is ever called."""

from __future__ import annotations

import json

import pytest

from offercheck.checks import search as search_mod


def hit(title: str, url: str, snippet: str = "") -> dict:
    return {"title": title, "url": url, "snippet": snippet}


def test_role_found_is_clean_evidence():
    result, meta = search_mod.search_presence(
        "Acme Robotics",
        "Backend Intern",
        external=[
            hit(
                "Backend Intern at Acme Robotics",
                "https://unstop.com/jobs/123",
                "Acme Robotics is hiring a Backend Intern.",
            )
        ],
        provider="none",
    )
    assert result.triggered is False
    assert result.verified is True
    assert "unstop.com" in result.reason
    assert meta["signals"]["role_posted"] is True


def test_company_found_but_role_absent_is_unverified_not_a_flag():
    result, meta = search_mod.search_presence(
        "Acme Robotics",
        "Data Analyst",
        external=[hit("Acme Robotics reviews", "https://ambitionbox.com/acme", "412 reviews")],
        provider="none",
    )
    assert result.triggered is False
    assert result.verified is False
    assert "no public posting" in result.reason
    assert meta["signals"]["role_posted"] is False


def test_no_results_abstains_and_returns_queries():
    result, meta = search_mod.search_presence("Ghost Holdings", "Intern", provider="none")
    assert result.triggered is False
    assert result.verified is False
    assert "no search provider configured" in result.reason
    joined = " ".join(meta["queries"])
    for site in ("unstop.com", "linkedin.com/jobs", "naukri.com", "indeed.com"):
        assert site in joined


def test_provider_error_abstains_without_raising(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("provider 500")

    monkeypatch.setitem(search_mod._PROVIDERS, "tavily", boom)
    result, meta = search_mod.search_presence(
        "Acme Robotics", "Intern", provider="tavily", key="fake"
    )
    assert result.triggered is False
    assert result.verified is False
    assert "provider error" in result.reason


def test_provider_results_are_normalised(monkeypatch):
    monkeypatch.setitem(
        search_mod._PROVIDERS,
        "brave",
        lambda q, k: [
            search_mod.Hit(
                "Backend Intern at Acme Robotics",
                "https://naukri.com/acme",
                "Acme Robotics is hiring a Backend Intern in Pune.",
            )
        ],
    )
    result, meta = search_mod.search_presence(
        "Acme Robotics", "Intern", provider="brave", key="fake"
    )
    assert result.verified is True
    assert meta["sources_checked"] == ["naukri.com"]


def test_headcount_reviews_and_funding_are_parsed():
    _, meta = search_mod.search_presence(
        "Acme Robotics",
        None,
        external=[
            hit(
                "Acme Robotics",
                "https://ambitionbox.com/acme",
                "Acme Robotics has 450 employees and 1,204 reviews. Series A funded.",
            )
        ],
        provider="none",
    )
    assert meta["signals"]["headcount"] == "450"
    assert meta["signals"]["review_count"] == "1,204"
    assert meta["signals"]["funding"] is True


@pytest.mark.parametrize("provider", ["none", "", "unknown-provider"])
def test_unconfigured_provider_never_raises(provider, monkeypatch):
    for name in ("SEARCH_PROVIDER", "SEARCH_API_KEY", "SEARCH_API_KEYS", *[f"SEARCH_API_KEY_{n}" for n in range(2, 5)]):
        monkeypatch.delenv(name, raising=False)
    result, _ = search_mod.search_presence("Acme", "Intern", provider=provider)
    assert result.verified is False


def _no_env_keys(monkeypatch):
    for name in ("SEARCH_API_KEY", "SEARCH_API_KEYS", *[f"SEARCH_API_KEY_{n}" for n in range(2, 5)]):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(search_mod, "_next_seed", lambda: 0)


def test_rotator_retries_with_next_key_after_rate_limit(monkeypatch):
    _no_env_keys(monkeypatch)
    used = []
    failures = []

    def fake(query, key):
        used.append(key)
        if len(failures) == 0:
            failures.append(key)
            raise RuntimeError("429 RPD exceeded for SECRET_A")
        return [search_mod.Hit("Backend Intern at Acme", "https://naukri.com/x", "Backend Intern")]

    monkeypatch.setitem(search_mod._PROVIDERS, "tavily", fake)
    result, meta = search_mod.search_presence(
        "Acme", "Backend Intern", provider="tavily", key=["SECRET_A", "SECRET_B"]
    )

    assert failures == ["SECRET_A"]
    assert used[:2] == ["SECRET_A", "SECRET_B"]
    assert result.verified is True
    assert meta["keys_available"] == 2


def test_rotator_spreads_each_query_over_the_pool(monkeypatch):
    _no_env_keys(monkeypatch)
    used = []

    def fake(query, key):
        used.append(key)
        return [search_mod.Hit("Backend Intern at Acme", "https://naukri.com/x", "Backend Intern")]

    monkeypatch.setitem(search_mod._PROVIDERS, "tavily", fake)
    search_mod.search_presence(
        "Acme", "Backend Intern", provider="tavily", key=["k1", "k2", "k3", "k4"]
    )
    assert used[:4] == ["k1", "k2", "k3", "k4"]
    assert used[4] == "k1"


def test_four_env_keys_are_loaded(monkeypatch):
    _no_env_keys(monkeypatch)
    for n, value in enumerate(["env1", "env2", "env3", "env4"], start=1):
        name = "SEARCH_API_KEY" if n == 1 else f"SEARCH_API_KEY_{n}"
        monkeypatch.setenv(name, value)

    used = []
    monkeypatch.setitem(
        search_mod._PROVIDERS,
        "tavily",
        lambda q, k: (used.append(k), [search_mod.Hit("Backend Intern at Acme", "https://naukri.com/x", "Backend Intern")])[1],
    )
    _, meta = search_mod.search_presence("Acme", "Backend Intern", provider="tavily")
    assert sorted(set(used)) == ["env1", "env2", "env3", "env4"]
    assert meta["keys_available"] == 4


def test_keys_and_error_text_are_never_leaked(monkeypatch):
    _no_env_keys(monkeypatch)

    def fake(query, key):
        raise RuntimeError(f"quota exhausted for {key}")

    monkeypatch.setitem(search_mod._PROVIDERS, "tavily", fake)
    result, meta = search_mod.search_presence(
        "Acme", "Intern", provider="tavily", key=["TOPSECRET123"]
    )
    assert result.verified is False
    assert "provider error" in result.reason
    assert "TOPSECRET123" not in json.dumps([result.to_dict(), meta])


def test_all_keys_failing_abstains_without_crashing(monkeypatch):
    _no_env_keys(monkeypatch)
    monkeypatch.setitem(
        search_mod._PROVIDERS, "tavily", lambda q, k: (_ for _ in ()).throw(TimeoutError())
    )
    result, meta = search_mod.search_presence(
        "Acme", "Intern", provider="tavily", key=["a", "b"]
    )
    assert result.triggered is False
    assert result.verified is False
    assert meta["sources_checked"] == []


def test_no_configured_key_abstains(monkeypatch):
    _no_env_keys(monkeypatch)
    result, meta = search_mod.search_presence("Acme", "Intern", provider="tavily")
    assert result.verified is False
    assert "no search provider configured" in result.reason
    assert meta["keys_available"] == 0
