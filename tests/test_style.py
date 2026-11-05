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
    assert LIGHT["page"] == "#FAF9F6" and LIGHT["card"] == "#FFFFFF" and LIGHT["ink"] == "#1D1D1B"
    assert LIGHT["muted"] == "#6B6A66" and LIGHT["line"] == "#E3E1DA"
    assert LIGHT["talk"] == "#EB6834" and LIGHT["build"] == "#2A78D6"


@pytest.mark.parametrize("mode", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize("text", ["ink", "muted", "talk_text", "build_text"])
@pytest.mark.parametrize("background", ["page", "card"])
def test_text_is_readable(mode, text, background):
    assert contrast(mode[text], mode[background]) >= 4.5
