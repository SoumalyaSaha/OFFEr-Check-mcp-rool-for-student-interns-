"""check_sender_email tests. Network is always mocked — these must pass offline."""

from __future__ import annotations

import datetime as dt

import dns.resolver
import pytest

from offercheck.checks import email as email_mod
from offercheck.checks import network


class _Record:
    creation_date = dt.datetime(2010, 1, 1)


@pytest.fixture(autouse=True)
def fake_network(monkeypatch):
    monkeypatch.setattr(
        network.dns.resolver, "resolve", lambda *args, **kwargs: [object()]
    )
    monkeypatch.setattr(network.whois_lib, "whois", lambda *args, **kwargs: _Record())


def names(results):
    return {r.name: r for r in results}


def test_free_provider_is_flagged():
    found = names(email_mod.check_email("offers2026@gmail.com"))
    assert found["free_email_provider"].triggered is True


def test_company_domain_is_not_flagged_as_free():
    found = names(email_mod.check_email("hr@acme.com"))
    assert found["free_email_provider"].triggered is False


@pytest.mark.parametrize(
    "email,company",
    [
        ("hr@acme-robotics-careers.com", "Acme Robotics"),
        ("hr@acme-robotic.com", "Acme Robotics"),
        ("careers@rnicrosoft.com", "Microsoft"),
    ],
)
def test_lookalike_domains_are_flagged(email, company):
    found = names(email_mod.check_email(email, company))
    assert found["lookalike_domain"].triggered is True
    assert found["lookalike_domain"].severity == "high"


def test_exact_company_domain_passes():
    found = names(email_mod.check_email("hr@acme-robotics.com", "Acme Robotics"))
    assert found["lookalike_domain"].triggered is False


def test_invalid_email_returns_unverified_instead_of_raising():
    results = email_mod.check_email("definitely-not-an-email")
    assert len(results) == 1
    assert results[0].verified is False


def test_nxdomain_is_a_high_severity_finding(monkeypatch):
    def boom(*args, **kwargs):
        raise dns.resolver.NXDOMAIN()

    monkeypatch.setattr(network.dns.resolver, "resolve", boom)
    found = names(email_mod.check_email("hr@nowhere-at-all.example"))
    assert found["mx_records"].triggered is True
    assert found["mx_records"].severity == "high"


def test_whois_failure_is_unverified_not_an_exception(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("whois port blocked")

    monkeypatch.setattr(network.whois_lib, "whois", boom)
    found = names(email_mod.check_email("hr@acme.com"))
    assert found["domain_age"].verified is False
    assert found["domain_age"].triggered is False


def test_young_domain_is_flagged(monkeypatch):
    class _New:
        creation_date = dt.datetime.utcnow() - dt.timedelta(days=30)

    monkeypatch.setattr(network.whois_lib, "whois", lambda *a, **k: _New())
    found = names(email_mod.check_email("hr@brand-new-domain.com"))
    assert found["domain_age"].triggered is True
