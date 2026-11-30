"""The two Stitch screens: exact palette, glass meter, no login."""

from __future__ import annotations

from pathlib import Path
import re

PAGE = Path(__file__).resolve().parents[1] / "src" / "offercheck" / "interfaces" / "static" / "index.html"


def test_two_screens_only():
    html = PAGE.read_text(encoding="utf-8")
    assert 'id="home"' in html
    assert 'id="report"' in html
    assert html.count('<section id=') == 2


def test_exact_palette_is_used():
    html = PAGE.read_text(encoding="utf-8")
    for color in ("#FAF3EB", "#F1E4D3", "#E0CDB5", "#5D3A29", "#2E1B12", "#7A5C4A",
                  "#C98A4B", "#B3392F", "#D98E04", "#4F7A4A", "#A89484", "#1E1410", "#2C1D16"):
        assert color in html


def test_glass_is_only_on_the_meter_and_has_both_prefixes():
    html = PAGE.read_text(encoding="utf-8")
    assert len(re.findall(r"(?<!-)backdrop-filter:\s*blur\(22px\)", html)) == 1
    assert "-webkit-backdrop-filter: blur(22px)" in html
    assert "rgba(255, 255, 255, 0.35)" in html
    assert "rgba(0, 0, 0, 0.5)" in html


def test_language_toggle_and_no_login_ui():
    html = PAGE.read_text(encoding="utf-8")
    assert "বাংলা" in html and 'id="en"' in html and 'id="bn"' in html
    assert "type=\"password\"" not in html
    assert "Login" not in html and "Sign up" not in html


def test_screenshot_ocr_is_client_side_and_friendly_on_failure():
    html = PAGE.read_text(encoding="utf-8")
    assert "Tesseract.recognize(file,'eng')" in html or "Tesseract.recognize(file, 'eng')" in html
    assert "We couldn't read this, try pasting the text." in html
    assert "stays on your device" in html


def test_conclusion_bar_is_last_before_footer():
    html = PAGE.read_text(encoding="utf-8")
    assert html.index('id="conclusion"') > html.index('id="groups"')
    assert html.index('id="conclusion"') < html.index("<footer")


def test_report_sections_are_present():
    html = PAGE.read_text(encoding="utf-8")
    for section in ("id=\"needle\"", "id=\"votes\"", "id=\"passed\"", "id=\"flagged\"",
                    "id=\"groups\"", "id=\"mca\"", "id=\"official\"", "id=\"tally\""):
        assert section in html


def test_mobile_first_and_stitch_dark_palette():
    html = PAGE.read_text(encoding="utf-8")
    assert "width=device-width" in html
    assert "bg-[#1E1410]" in html
    assert "sm:grid-cols-3 lg:grid-cols-5" in html
