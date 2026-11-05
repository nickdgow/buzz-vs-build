"""The site's look (editorial redesign, Nov 5): colors per mode, self-hosted fonts, card styles.

Streamlit keeps choosing light or dark from the visitor's device; this CSS sets our
colors for each. Nothing goes in config.toml's [theme]: any setting there turns
off the automatic dark mode (checked Nov 5).
"""

from __future__ import annotations

import streamlit as st

# Text colors pass 4.5:1 on both backgrounds (tests/test_style.py). talk and build
# are the chart-line colors; talk_text and build_text are the deeper shades for words.
LIGHT = {"page": "#FAF9F6", "card": "#FFFFFF", "ink": "#1D1D1B", "muted": "#6B6A66",
         "line": "#E3E1DA", "talk": "#EB6834", "build": "#2A78D6",
         "talk_text": "#B54A1A", "build_text": "#1F66BC", "chip": "#F0EEE8"}
DARK = {"page": "#1A1917", "card": "#24231F", "ink": "#F2F0EA", "muted": "#A9A69E",
        "line": "#34322E", "talk": "#F07A45", "build": "#4F93E6",
        "talk_text": "#F08A57", "build_text": "#6AA6F0", "chip": "#2E2D29"}
PLOT_FONT = "Inter, sans-serif"
SERIF = "Fraunces, Georgia, serif"
SANS = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def _variables(colors: dict[str, str]) -> str:
    """CSS custom properties, one per color: --bvb-page, --bvb-ink, ..."""
    return " ".join(f"--bvb-{name.replace('_', '-')}: {value};" for name, value in colors.items())


CSS = f"""<style>
@font-face {{ font-family: "Inter"; src: url("/app/static/fonts/Inter-Variable.ttf") format("truetype");
  font-weight: 100 900; font-display: swap; }}
@font-face {{ font-family: "Fraunces"; src: url("/app/static/fonts/Fraunces-Variable.ttf") format("truetype");
  font-weight: 100 900; font-display: swap; }}
:root {{ {_variables(LIGHT)} }}
@media (prefers-color-scheme: dark) {{ :root {{ {_variables(DARK)} }} }}

.stApp, [data-testid="stHeader"] {{ background: var(--bvb-page); color: var(--bvb-ink); }}
.stApp :is(p, li, label, input, textarea, button, td, th, small),
.stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stCaptionContainer"],
.stApp [data-baseweb="select"] div,
.stApp [data-testid="stMetricLabel"] {{ font-family: {SANS}; }}
.stApp :is(h1, h2, h3), .stApp [data-testid="stMetricValue"] {{
  font-family: {SERIF}; letter-spacing: -0.015em; }}
.stApp [data-testid="stCaptionContainer"], .stApp small {{ color: var(--bvb-muted); }}
.stApp [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{
  border-color: var(--bvb-line); }}
.stApp [data-testid="stTextInputRootElement"] {{
  background: var(--bvb-card); border-color: var(--bvb-line); border-radius: 12px; }}
/* Streamlit 1.65's dropdown is a react-aria ComboBox; its box is the role=group div. */
.stApp [data-testid="stSelectbox"] [role="group"] {{
  background: var(--bvb-card); border: 1px solid var(--bvb-line); border-radius: 12px; }}
.stApp [data-testid="stBaseButton-secondary"] {{
  background: var(--bvb-card); border-color: var(--bvb-line); color: var(--bvb-ink); border-radius: 10px; }}
.stApp [data-testid="stBaseButton-secondary"]:hover {{ border-color: var(--bvb-ink); color: var(--bvb-ink); }}

.bvb-talk {{ color: var(--bvb-talk-text); }}
.bvb-build {{ color: var(--bvb-build-text); }}
.bvb-muted {{ color: var(--bvb-muted); }}
.bvb-card {{ background: var(--bvb-card); border: 1px solid var(--bvb-line); border-radius: 14px; }}
</style>"""


def inject() -> None:
    """Add the site's CSS to the page (once per run; renders nothing visible)."""
    st.html(CSS)
