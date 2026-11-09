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
/* Typed text in our colors: if a visitor's Streamlit menu theme differs from their device,
   Streamlit's text color would sit on our box color (near-white on white). */
.stApp [data-testid="stTextInputRootElement"] input, .stApp [data-testid="stSelectbox"] input {{
  color: var(--bvb-ink); -webkit-text-fill-color: var(--bvb-ink); }}
.stApp [data-testid="stTextInputRootElement"] input::placeholder {{
  color: var(--bvb-muted); -webkit-text-fill-color: var(--bvb-muted); }}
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
.bvb-label {{ font: 600 11px/1.3 {SANS}; letter-spacing: .08em; text-transform: uppercase;
  color: var(--bvb-muted); }}

.st-key-bvb-range [data-testid="stCaptionContainer"] p {{ white-space: nowrap; }}

/* Result cards: every bordered box is keyed bvbcard-* in app/streamlit_app.py. */
[class*="st-key-bvbcard"] {{ background: var(--bvb-card); border-color: var(--bvb-line) !important;
  border-radius: 14px; }}
.st-key-back_home button {{ padding-left: 0; color: var(--bvb-muted); }}

/* Landing hero */
.bvb-hero {{ padding: 1.5rem 0 .25rem; }}
.bvb-tagline {{ font-family: {SERIF} !important; font-weight: 650; color: var(--bvb-ink);
  font-size: clamp(2.6rem, 5.4vw, 4.4rem); line-height: 1.02; letter-spacing: -0.025em;
  margin: 0 0 1rem; padding: 0; }}
.bvb-lede {{ font: 400 1.15rem/1.55 {SANS}; color: var(--bvb-muted); margin: 0 0 .5rem;
  max-width: 34rem; }}

/* Story card */
.bvb-story {{ padding: 1.25rem 1.4rem 1.1rem; margin-top: 1.5rem; }}
.bvb-story-title {{ font-family: {SERIF} !important; font-size: 1.7rem; line-height: 1.15;
  color: var(--bvb-ink); margin: .3rem 0 .4rem; padding: 0; }}
.bvb-spark {{ display: block; width: 100%; height: 120px; margin: .25rem 0 .5rem; }}
.bvb-nums {{ display: flex; gap: 1.6rem; font: 400 .9rem {SANS}; color: var(--bvb-muted); }}
.bvb-nums b {{ display: block; font: 650 1.8rem/1.1 {SERIF}; letter-spacing: -0.02em; }}
.bvb-story-line {{ font: 400 .95rem/1.45 {SANS}; color: var(--bvb-ink); margin: .7rem 0 .3rem; }}
.bvb-more {{ color: var(--bvb-muted); white-space: nowrap; }}
.bvb-note {{ font: 400 .78rem {SANS}; color: var(--bvb-muted); }}

/* Gap cards */
.bvb-gap {{ padding: .9rem 1.1rem; font: 400 .92rem/1.5 {SANS}; color: var(--bvb-muted); }}
.bvb-gap strong {{ display: block; font: 650 1.1rem/1.3 {SANS}; color: var(--bvb-ink);
  margin: .15rem 0 .1rem; }}

/* Category chips and table */
.stApp [data-testid="stButtonGroup"] button {{ border-radius: 999px; background: var(--bvb-card);
  border-color: var(--bvb-line); color: var(--bvb-ink); }}
.stApp [data-testid="stButtonGroup"] button:hover {{ border-color: var(--bvb-ink); color: var(--bvb-ink); }}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] {{ background: var(--bvb-ink);
  border-color: var(--bvb-ink); color: var(--bvb-page); }}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] * {{ color: var(--bvb-page); }}
.stApp a, .stApp a:visited {{ color: var(--bvb-build-text); text-decoration-thickness: 1px;
  text-underline-offset: 2px; }}
.bvb-table-head {{ margin-top: .5rem; }}
.bvb-table-title {{ font-family: {SERIF} !important; font-size: 1.6rem; color: var(--bvb-ink);
  margin: 0 0 .2rem; padding: 0; }}
.st-key-bvb-table, .st-key-bvb-table [data-testid="stVerticalBlock"] {{ gap: 2px !important; }}
.bvb-row {{ display: grid; grid-template-columns: minmax(0, 1.6fr) .8fr .8fr 1.5fr .7fr;
  gap: .75rem; align-items: center; padding: .6rem .8rem; border-radius: 10px;
  font: 400 .95rem/1.3 {SANS}; color: var(--bvb-ink); background: var(--bvb-card);
  border: 1px solid var(--bvb-line); }}
.bvb-row-head {{ background: transparent; border-color: transparent; padding-bottom: .2rem;
  font: 600 11px/1.3 {SANS}; letter-spacing: .08em; text-transform: uppercase;
  color: var(--bvb-muted); }}
.bvb-row-topic {{ font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.bvb-row .bvb-signal {{ font-size: .85rem; color: var(--bvb-muted); }}
.bvb-row-stories {{ text-align: right; color: var(--bvb-muted); }}
.bvb-row-thin, .bvb-row-thin .bvb-talk, .bvb-row-thin .bvb-build {{ color: var(--bvb-muted); }}
[class*="st-key-bvbtap-row"]:hover .bvb-row,
[class*="st-key-bvbtap-row"]:has(button:focus-visible) .bvb-row {{
  outline: 2px solid color-mix(in srgb, var(--bvb-ink) 30%, transparent); outline-offset: -1px; }}
@media (max-width: 480px) {{
  .bvb-row {{ grid-template-columns: minmax(0, 1.3fr) .8fr .8fr 1.3fr; gap: .5rem;
    padding: .55rem .6rem; font-size: .88rem; }}
  .bvb-row-stories {{ display: none; }}
  .bvb-row-topic {{ white-space: normal; overflow-wrap: anywhere; }}
}}

/* Clickable cards: the card's st.button is stretched invisibly over it (container key
   bvbtap-*), so the whole card is the click target and the button keeps its label for
   screen readers and keyboard focus. */
[class*="st-key-bvbtap-"] {{ position: relative; gap: 0; }}
[class*="st-key-bvbtap-"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {{
  position: absolute; inset: 0; z-index: 3; margin: 0; width: 100% !important;
  height: 100% !important; max-width: none !important; }}
/* Every layer between the container and the button stretches (Streamlit 1.65 wraps the
   button in a fit-to-label div; without this only the first ~150px were clickable). */
[class*="st-key-bvbtap-"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) :is(div, button) {{
  width: 100% !important; height: 100% !important; max-width: none !important; }}
[class*="st-key-bvbtap-"] [data-testid="stButton"] button {{ opacity: 0; cursor: pointer; }}
[class*="st-key-bvbtap-"] .bvb-card {{ transition: border-color .15s, box-shadow .15s; }}
[class*="st-key-bvbtap-"]:hover .bvb-card,
[class*="st-key-bvbtap-"]:has(button:focus-visible) .bvb-card {{
  border-color: var(--bvb-ink); box-shadow: 0 6px 24px rgba(0, 0, 0, .08); }}
/* Result page redesign (Nov 6): on wide screens every card in a keyed row is as tall as the
   tallest one (heights follow content, never fixed). Streamlit stacks columns under 640px. */
@media (min-width: 641px) {{
  :is(.st-key-bvb-toprow, .st-key-bvb-tiles, .st-key-bvb-newcharts) [data-testid="stHorizontalBlock"] {{
    align-items: stretch; }}
  :is(.st-key-bvb-toprow, .st-key-bvb-tiles, .st-key-bvb-newcharts) [data-testid="stColumn"]
    > [data-testid="stVerticalBlock"] {{ height: 100%; }}
  /* Streamlit 1.65 wraps each card in a stLayoutWrapper that doesn't grow; let it. */
  :is(.st-key-bvb-tiles, .st-key-bvb-newcharts) [data-testid="stColumn"] [data-testid="stLayoutWrapper"]:has([class*="st-key-bvbcard"]),
  :is(.st-key-bvb-tiles, .st-key-bvb-newcharts) [data-testid="stColumn"] [class*="st-key-bvbcard"],
  .st-key-bvb-toprow [data-testid="stColumn"] [data-testid="stLayoutWrapper"]:has([class*="st-key-bvbcard-overview"]),
  .st-key-bvb-toprow [data-testid="stColumn"] [class*="st-key-bvbcard-overview"] {{ flex: 1 1 auto; }}
}}
/* Phones: the topic overview (the top row's second column) comes before the chart. */
@media (max-width: 640px) {{
  .st-key-bvb-toprow [data-testid="stColumn"]:nth-child(2) {{ order: -1; }}
}}
/* Topic overview card: serif title, plain text, a muted source line at the bottom. */
.st-key-bvbcard-overview .stHtml, .st-key-bvbcard-overview .bvb-ov {{ height: 100%; }}
.bvb-ov {{ display: flex; flex-direction: column; }}
.bvb-ov-title {{ font-family: {SERIF} !important; font-weight: 600; font-size: 1.5rem;
  letter-spacing: -0.01em; margin: 0 0 .4rem; color: var(--bvb-ink); }}
.bvb-ov-text {{ margin: 0 0 .6rem; line-height: 1.55; color: var(--bvb-ink); }}
.bvb-ov-src {{ margin: auto 0 0; font-size: .78rem; font-style: italic; color: var(--bvb-muted); }}
.bvb-ov-toggle, .bvb-ov-more {{ display: none; }}
@media (max-width: 640px) {{
  .bvb-ov-text {{ display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical;
    overflow: hidden; }}
  .bvb-ov-more {{ display: inline-block; margin: -0.3rem 0 .5rem; cursor: pointer;
    color: var(--bvb-build-text); font-size: .85rem; }}
  .bvb-ov-toggle:checked ~ .bvb-ov-text, .bvb-ov-short {{ display: block; -webkit-line-clamp: unset; }}
  .bvb-ov-toggle:checked ~ .bvb-ov-more {{ display: none; }}
}}
/* Who's building it: each name on its own line above its bar; names never truncate. */
.bvb-who-row {{ margin: 9px 0; font-size: .82rem; }}
.bvb-who-name {{ overflow-wrap: anywhere; }}
.bvb-who-name a {{ color: var(--bvb-build-text); text-decoration: none; }}
.bvb-who-track {{ display: flex; align-items: center; gap: 6px; margin-top: 3px;
  color: var(--bvb-muted); font-variant-numeric: tabular-nums; }}
.bvb-who-bar {{ height: 12px; border-radius: 3px; min-width: 2px; background: var(--bvb-build); }}
.bvb-who-bar.bvb-who-rest {{ background: var(--bvb-muted); opacity: .45; }}
</style>"""


def inject() -> None:
    """Add the site's CSS to the page (once per run; renders nothing visible)."""
    st.html(CSS)
