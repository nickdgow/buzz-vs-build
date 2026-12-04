"""Tests for the site's colors: every text color is readable on its backgrounds, in both modes."""

from __future__ import annotations

import pytest

from app.style import DARK, LIGHT


def luminance(hex_color: str) -> float:
    """WCAG relative luminance of a #RRGGBB color."""
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two colors."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_light_mode_uses_the_approved_colors():
    # Dec 3: a lighter page (#FFFFF9, was #FAF9F6), then amber talk and indigo building
    # (were orange #EB6834 and blue #2A78D6), chosen for the best colorblind separation.
    assert LIGHT["page"] == "#FFFFF9" and LIGHT["card"] == "#FFFFFF" and LIGHT["ink"] == "#1D1D1B"
    assert LIGHT["muted"] == "#6B6A66" and LIGHT["line"] == "#E3E1DA"
    assert LIGHT["talk"] == "#D37E01" and LIGHT["build"] == "#6263E4"


@pytest.mark.parametrize("line", ["talk", "build"])
def test_chart_colors_read_in_both_modes(line):
    # Charts, sparklines, and the logo use the light line colors in both modes (they can't
    # read CSS), so each must show on the light card and the dark card (3:1 for marks).
    assert contrast(LIGHT[line], LIGHT["card"]) >= 3
    assert contrast(LIGHT[line], DARK["card"]) >= 3


def test_rgba_makes_a_see_through_fill_from_a_line_color():
    from app.style import rgba
    assert rgba("#D37E01", 0.3) == "rgba(211,126,1,0.3)"


def test_logo_uses_the_line_colors():
    from pathlib import Path
    svg = Path(__file__).resolve().parents[1].joinpath("app", "static", "logo.svg").read_text()
    assert f'fill="{LIGHT["talk"]}"' in svg and f'fill="{LIGHT["build"]}"' in svg


def test_our_data_sections_have_separator_lines():
    # Dec 3: a thin line above each section heading on the Our data page.
    from app.style import CSS
    assert ".st-key-bvb-ourdata h3 { border-top: 1px solid var(--bvb-line);" in CSS


def test_colors_follow_the_settings_menu_theme():
    # Dec 3: colors followed the device only, so choosing Dark in Streamlit's Settings menu on
    # a light device left a light page with white chart labels. light-dark() reads the theme
    # Streamlit marks on the page (CSS color-scheme), so the menu choice wins.
    from app.style import CSS
    for name in LIGHT:
        var = name.replace("_", "-")
        assert f"--bvb-{var}: light-dark({LIGHT[name]}, {DARK[name]});" in CSS
    assert "prefers-color-scheme" not in CSS


def test_popups_follow_the_settings_menu_theme():
    # Pop-ups render outside the page Streamlit marks, so a script copies the mark onto <html>.
    from app.style import CSS, THEME_SYNC
    assert 'html[data-bvb-scheme="dark"] [data-testid="stPopoverBody"] { color-scheme: dark; }' in CSS
    assert 'html[data-bvb-scheme="light"] [data-testid="stPopoverBody"] { color-scheme: light; }' in CSS
    assert "colorScheme" in THEME_SYNC and "bvbScheme" in THEME_SYNC and "MutationObserver" in THEME_SYNC
    # Its empty slot would still take a row gap (16 px above Home's tagline), so it's hidden.
    assert '<script id="bvb-theme-sync">' in THEME_SYNC
    assert ".stElementContainer:has(#bvb-theme-sync) { display: none; }" in CSS


@pytest.mark.parametrize("mode", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize("text", ["ink", "muted", "talk_text", "build_text"])
@pytest.mark.parametrize("background", ["page", "card"])
def test_text_is_readable(mode, text, background):
    assert contrast(mode[text], mode[background]) >= 4.5


def test_typed_text_uses_our_ink_color():
    # Final review: with Streamlit's menu theme differing from the device, typed text could
    # be near-white on our white box. Pin it to our ink in both the box and the dropdown.
    from app.style import CSS
    assert "-webkit-text-fill-color: var(--bvb-ink)" in CSS


def test_long_topic_names_wrap_on_phones():
    # Final review: "Humanoid robots" showed as "Humanoid r…" at 390 px.
    from app.style import CSS
    phone = CSS[CSS.index("@media (max-width: 480px)"):]
    assert ".bvb-row-topic" in phone and "white-space: normal" in phone
