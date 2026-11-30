"""check_company_domain tests. HTTP is mocked, so they run offline."""

from __future__ import annotations

import datetime as dt

import pytest

from offercheck.checks import domain as domain_mod
from offercheck.checks import network

OLD = dt.datetime(2012, 1, 1)

PAGE = "<html><body>" + ("Acme Robotics builds robots. " * 20) + "</body></html>"
CAREERS = "<html><body>" + ("Jobs at Acme Robotics. " * 20) + "</body></html>"


class _Record:
    creation_date = OLD


@pytest.fixture(autouse=True)
def fake_network(monkeypatch):
    monkeypatch.setattr(network.whois_lib, "whois", lambda *a, **k: _Record())


def make_fetch(pages: dict[str, tuple[int, str]]):
    def fetch(url: str):
        if url in pages:
            return pages[url]
        raise ConnectionError(f"no route to {url}")

    return fetch


def by_name(results):
    return {r.name: r for r in results}


def test_clean_company_with_listed_role(monkeypatch):
    monkeypatch.setattr(
        domain_mod,
        "fetch_text",
        make_fetch(
            {
                "https://acme.com": (200, PAGE),
                "https://acme.com/careers": (200, CAREERS + " Backend Intern "),
            }
        ),
    )
    found = by_name(domain_mod.check_domain("acme.com", "Acme Robotics", "Backend Intern"))
    assert found["site_reachable"].triggered is False
    assert found["careers_page"].triggered is False
    assert found["role_listed"].triggered is False
    assert found["role_listed"].verified is True


def test_role_absent_is_unverified_not_a_flag(monkeypatch):
    monkeypatch.setattr(
        domain_mod,
        "fetch_text",
        make_fetch(
            {
                "https://acme.com": (200, PAGE),
                "https://acme.com/careers": (200, CAREERS),
            }
        ),
    )
    found = by_name(domain_mod.check_domain("acme.com", "Acme Robotics", "Data Analyst"))
    assert found["role_listed"].triggered is False
    assert found["role_listed"].verified is False


def test_wrong_company_on_site_is_flagged(monkeypatch):
    monkeypatch.setattr(
        domain_mod,
        "fetch_text",
        make_fetch(
            {
                "https://acme.com": (200, PAGE),
                "https://acme.com/careers": (200, CAREERS),
            }
        ),
    )
    found = by_name(domain_mod.check_domain("acme.com", "Globex Corporation"))
    assert found["site_identity"].triggered is True


def test_dead_site_returns_unverified_for_everything(monkeypatch):
    monkeypatch.setattr(domain_mod, "fetch_text", make_fetch({}))
    found = by_name(domain_mod.check_domain("dead.example", "Acme", "Intern"))
    assert found["site_reachable"].verified is False
    assert found["careers_page"].verified is False
    assert found["role_listed"].verified is False


def test_invalid_domain_does_not_raise():
    results = domain_mod.check_domain("not a domain", "Acme")
    assert len(results) == 1
    assert results[0].verified is False


def test_scheme_and_path_are_stripped(monkeypatch):
    monkeypatch.setattr(
        domain_mod,
        "fetch_text",
        make_fetch(
            {
                "https://acme.com": (200, PAGE),
                "https://acme.com/careers": (200, CAREERS),
            }
        ),
    )
    found = by_name(domain_mod.check_domain("https://acme.com/careers/123", "Acme Robotics"))
    assert found["site_reachable"].triggered is False
