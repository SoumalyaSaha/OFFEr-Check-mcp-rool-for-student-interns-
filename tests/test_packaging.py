"""Packaging contract: two console scripts and both interfaces shipped."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_console_scripts_are_declared():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'offercheck-mcp = "offercheck.server:main"' in pyproject
    assert 'offercheck-web = "offercheck.interfaces.web_app:run"' in pyproject


def test_static_page_is_inside_the_package():
    page = ROOT / "src" / "offercheck" / "interfaces" / "static" / "index.html"
    assert page.is_file()


def test_readme_has_the_honesty_contract_and_all_client_configs():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "OfferCheck flags risk signals. It cannot certify an offer as genuine." in readme
    for client in ("Claude Code", "Claude Desktop", "Codex CLI", "Gemini CLI",
                   "Cursor", "Antigravity", "OpenCode", "VS Code"):
        assert client in readme
    assert "Never scrape" in readme or "never scrapes" in readme
