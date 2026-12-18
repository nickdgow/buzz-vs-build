"""The site's look (editorial redesign, Nov 5): colors per mode, self-hosted fonts, card styles.

Streamlit picks light or dark from the visitor's device, or from its Settings menu when
the visitor chooses there, and marks its page with CSS color-scheme. Our colors use
light-dark(), which reads that mark, so they always match Streamlit's own parts (Dec 3;
they used to follow the device only). Nothing goes in config.toml's [theme]: any
setting there turns off the automatic dark mode (checked Nov 5).
"""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

# Text colors pass 4.5:1 on both backgrounds (tests/test_style.py). talk and build
# are the line colors; talk_text and build_text are the shades for words. Charts,
# sparklines, and the logo use LIGHT's line colors in both modes, so those read on
# both cards. Amber talk and indigo building (Dec 3): the best colorblind separation
# of the pairs prototyped.
LIGHT = {"page": "#EEF0EF", "card": "#FFFFFF", "ink": "#121417", "muted": "#59606A",
         "line": "#DCE0E1", "rule": "#121417", "grid": "rgba(18,20,23,.045)",
         "talk": "#D37E01", "build": "#6263E4",
         "talk_text": "#9A5A00", "build_text": "#4943C1", "chip": "#E4E7E8"}
DARK = {"page": "#111416", "card": "#171B1E", "ink": "#E6EAEC", "muted": "#9AA3AA",
        "line": "#252B2F", "rule": "#3A4247", "grid": "rgba(230,235,238,.035)",
        "talk": "#D37E01", "build": "#7575E9",
        "talk_text": "#D37E01", "build_text": "#7D7EF3", "chip": "#1F2427"}
# Instrument look (Dec 17): Archivo for words (a wide cut for headlines, set per rule with
# font-variation-settings "wdth"), IBM Plex Mono for numbers, labels, and buttons.
DISPLAY = '"Archivo", "Helvetica Neue", Arial, sans-serif'
TEXT = DISPLAY
MONO = '"IBM Plex Mono", ui-monospace, Menlo, monospace'
PLOT_FONT = '"IBM Plex Mono", monospace'



def rgba(hex_color: str, alpha: float) -> str:
    """A see-through version of a #RRGGBB color, for chart fills: rgba(r,g,b,alpha)."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


def _variables() -> str:
    """CSS custom properties, one per color, each light-dark(light, dark): --bvb-page, ..."""
    return " ".join(f"--bvb-{name.replace('_', '-')}: light-dark({LIGHT[name]}, {DARK[name]});"
                    for name in LIGHT)


# Pop-ups render outside the page Streamlit marks, so light-dark() there would always pick
# light. This copies the mark onto <html> (data-bvb-scheme) whenever the theme changes.
THEME_SYNC = """<script id="bvb-theme-sync">(() => {
  const app = document.querySelector('.stApp');
  if (!app) return;
  const sync = () => { document.documentElement.dataset.bvbScheme =
    getComputedStyle(app).colorScheme.includes('dark') ? 'dark' : 'light'; };
  sync();
  if (window.bvbSchemeApp !== app) {
    window.bvbSchemeApp = app;
    new MutationObserver(sync).observe(app, {attributes: true, attributeFilter: ['class']});
  }
})();</script>"""


# The noise and signal backdrop (Dec 11): app/backdrop.js with the site's line colors filled in.
_PALETTE = json.dumps({"light": {"talk": LIGHT["talk"], "build": LIGHT["build"]},
                       "dark": {"talk": DARK["talk"], "build": DARK["build"]}})
BACKDROP = ('<script id="bvb-backdrop-script">'
            + Path(__file__).with_name("backdrop.js").read_text().replace("__PALETTE__", _PALETTE)
            + "</script>")


CSS = f"""<style>
@font-face {{ font-family: "Archivo"; src: url("/app/static/fonts/Archivo-Variable.ttf") format("truetype");
  font-weight: 100 900; font-stretch: 62% 125%; font-display: swap; }}
@font-face {{ font-family: "IBM Plex Mono"; src: url("/app/static/fonts/IBMPlexMono-Regular.ttf") format("truetype");
  font-weight: 400; font-display: swap; }}
@font-face {{ font-family: "IBM Plex Mono"; src: url("/app/static/fonts/IBMPlexMono-Medium.ttf") format("truetype");
  font-weight: 500; font-display: swap; }}
@font-face {{ font-family: "IBM Plex Mono"; src: url("/app/static/fonts/IBMPlexMono-SemiBold.ttf") format("truetype");
  font-weight: 600; font-display: swap; }}
:root {{ {_variables()} }}
/* Pop-ups: the device's choice until THEME_SYNC reports the page's. */
:is([data-testid="stPopoverBody"], [data-testid="stDialog"]) {{ color-scheme: light dark; }}
html[data-bvb-scheme="light"] :is([data-testid="stPopoverBody"], [data-testid="stDialog"]) {{ color-scheme: light; }}
html[data-bvb-scheme="dark"] :is([data-testid="stPopoverBody"], [data-testid="stDialog"]) {{ color-scheme: dark; }}
/* Our data: a thin line above each section heading (Dec 3); headings wide (Dec 17). */
.st-key-bvb-ourdata :is(h2, h3) {{ font-variation-settings: "wdth" 112; font-weight: 750; }}
.st-key-bvb-ourdata h3 {{ border-top: 1px solid var(--bvb-line); padding-top: 1.4rem; margin-top: 1.9rem; }}
/* The script's empty slot would still take a row gap; it has run by the time this applies. */
.stElementContainer:has(#bvb-theme-sync) {{ display: none; }}
/* The noise and signal backdrop (Dec 11): a fixed canvas behind the page's content. */
#bvb-backdrop {{ position: fixed; inset: 0; width: 100vw; height: 100vh; z-index: 0;
  pointer-events: none; transition: opacity .6s ease; }}
[data-testid="stAppViewContainer"] {{ position: relative; z-index: 1; }}
.stElementContainer:has(#bvb-backdrop-script) {{ display: none; }}

.stApp, [data-testid="stHeader"] {{ background: var(--bvb-page); color: var(--bvb-ink); }}
/* Graph paper (Dec 17): a faint 16px grid behind everything. */
.stApp {{ background-image: linear-gradient(var(--bvb-grid) 1px, transparent 1px),
  linear-gradient(90deg, var(--bvb-grid) 1px, transparent 1px); background-size: 16px 16px; }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) :is(p, li, label, input, textarea, button, td, th, small),
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stMarkdownContainer"],
.stApp [data-testid="stCaptionContainer"],
.stApp [data-baseweb="select"] div,
.stApp [data-testid="stMetricLabel"] {{ font-family: {TEXT}; }}
.stApp :is(h1, h2, h3) {{ font-family: {DISPLAY}; letter-spacing: -0.015em; }}
/* Tile numbers (Dec 17): a readout in Plex Mono with even-width digits; the two growth
   tiles in their side's color, and each tile's name as a mono label. */
.stApp [data-testid="stMetricValue"] {{ font-family: {MONO}; font-variant-numeric: tabular-nums;
  font-weight: 500; font-size: clamp(1.8rem, 3vw, 2.5rem); letter-spacing: -0.02em; color: var(--bvb-ink); }}
.stApp [data-testid="stMetricValue"] * {{ font-family: inherit; font-weight: inherit; }}
.st-key-bvbcard-talk [data-testid="stMetricValue"] {{ color: var(--bvb-talk-text); }}
.st-key-bvbcard-build [data-testid="stMetricValue"] {{ color: var(--bvb-build-text); }}
.stApp [data-testid="stMetricLabel"] p {{ font: 500 11px/1.3 {MONO}; letter-spacing: .04em;
  text-transform: uppercase; color: var(--bvb-muted); }}
.stApp [data-testid="stCaptionContainer"], .stApp small {{ color: var(--bvb-muted); }}
.stApp [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{
  border-color: var(--bvb-rule); }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stTextInputRootElement"] {{
  background: var(--bvb-card); border-color: var(--bvb-rule); border-radius: 0; }}
/* Typed text in our colors: if a visitor's Streamlit menu theme differs from their device,
   Streamlit's text color would sit on our box color (near-white on white). */
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stTextInputRootElement"] input, .stApp [data-testid="stSelectbox"] input {{
  color: var(--bvb-ink); -webkit-text-fill-color: var(--bvb-ink); }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stTextInputRootElement"] input::placeholder {{
  color: var(--bvb-muted); -webkit-text-fill-color: var(--bvb-muted); }}
/* Streamlit 1.65's dropdown is a react-aria ComboBox; its box is the role=group div. */
:is(.stApp, [data-testid="stDialog"]) [data-testid="stSelectbox"] [role="group"] {{
  background: var(--bvb-card); border: 1px solid var(--bvb-rule); border-radius: 0; }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stBaseButton-secondary"] {{
  background: transparent; border-color: var(--bvb-rule); color: var(--bvb-ink); border-radius: 0; }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stBaseButton-secondary"]:hover {{ border-color: var(--bvb-ink); color: var(--bvb-ink); }}

/* Square edges on Streamlit's own boxes too, and mono uppercase buttons (Dec 17). */
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) :is(button, input, textarea, [data-testid="stTextInputRootElement"],
  [data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] details, [data-baseweb="tooltip"] div) {{
  border-radius: 0; }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid^="stBaseButton"] :is(p, span:not([data-testid="stIconMaterial"])),
.stApp [data-testid="stPopoverButton"] :is(p, span:not([data-testid="stIconMaterial"])) {{
  font-family: {MONO}; font-size: 12.5px; font-weight: 500; letter-spacing: .03em; text-transform: uppercase; }}
/* The top nav: mono uppercase words, no icons; the current page underlined in ink. */
[data-testid="stTopNavLink"] {{ background: transparent !important; border-radius: 0; }}
[data-testid="stTopNavLink"] :is(span, p) {{ font-family: {MONO}; font-size: 12px; font-weight: 500;
  letter-spacing: .04em; text-transform: uppercase; color: var(--bvb-muted); }}
[data-testid="stTopNavLink"][aria-current="page"] {{ box-shadow: none; border-bottom: 2px solid var(--bvb-ink); }}
[data-testid="stTopNavLink"][aria-current="page"] :is(span, p) {{ color: var(--bvb-ink); }}

.bvb-talk {{ color: var(--bvb-talk-text); }}
.bvb-build {{ color: var(--bvb-build-text); }}
.bvb-muted {{ color: var(--bvb-muted); }}
.bvb-card {{ background: var(--bvb-card); border: 1px solid var(--bvb-rule); border-radius: 0; }}
.bvb-label {{ font: 500 11px/1.3 {MONO}; letter-spacing: .04em; text-transform: uppercase;
  color: var(--bvb-muted); }}

.st-key-bvb-range [data-testid="stCaptionContainer"] p {{ white-space: nowrap; }}

/* Result cards: every bordered box is keyed bvbcard-* in app/streamlit_app.py. */
[class*="st-key-bvbcard"] {{ background: var(--bvb-card); border-color: var(--bvb-rule) !important;
  border-radius: 0; }}
.st-key-back_home button {{ padding-left: 0; color: var(--bvb-muted); }}

/* Home (Dec 17): a channel line, a wide question, one sentence, the bar; left-aligned. */
.st-key-bvb-home {{ max-width: 45rem; margin: 0 auto; padding-top: 7vh; }}
.bvb-home-hero {{ text-align: left; }}
.bvb-channels {{ display: flex; flex-wrap: wrap; gap: .4rem 1.6rem; margin: 0 0 1.1rem;
  font: 500 11.5px/1.3 {MONO}; letter-spacing: .04em; text-transform: uppercase; color: var(--bvb-muted); }}
.bvb-ch::before {{ content: ""; display: inline-block; width: 18px; height: 2px; margin-right: .5rem;
  vertical-align: middle; }}
.bvb-ch-talk::before {{ background: var(--bvb-talk); }}
.bvb-ch-build::before {{ background: var(--bvb-build); }}
.bvb-tagline {{ font-family: {DISPLAY} !important; font-weight: 780; color: var(--bvb-ink);
  font-variation-settings: "wdth" 116; font-size: clamp(2.6rem, 6vw, 4.6rem); line-height: .94;
  letter-spacing: -0.025em; margin: 0 0 1.1rem; padding: 0; }}
.bvb-lede {{ font: 400 1.15rem/1.55 {TEXT}; color: var(--bvb-muted); margin: 0 0 1.6rem;
  max-width: 36rem; }}
.st-key-bvb-home [data-testid="stCaptionContainer"] {{ text-align: left; padding-left: .3rem; }}
.st-key-bvb-home [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) {{
  width: 100% !important; display: flex; justify-content: flex-start; margin-top: 1.5rem; }}
.st-key-bvb-home [data-testid="stPageLink"] p {{ color: var(--bvb-build-text); font-weight: 500; }}
/* Home's findings (Task 7): one ruled panel under the bar; a mono header with the All topics
   link, a clickable row per finding (bvbtap-find-*), and a muted foot line. */
.st-key-bvb-findings {{ margin-top: 1.6rem; gap: 0; background: var(--bvb-card);
  border: 1px solid var(--bvb-ink); }}
.st-key-bvb-findhead {{ justify-content: space-between; padding: 6px 12px;
  border-bottom: 1px solid var(--bvb-ink); }}
.bvb-fhead {{ font: 500 11px/1.3 {MONO}; letter-spacing: .04em; text-transform: uppercase;
  color: var(--bvb-ink); }}
.st-key-bvb-home .st-key-bvb-findhead [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) {{
  width: auto !important; margin: 0; }}
.st-key-bvb-findhead [data-testid="stPageLink"] p {{ font: 500 11px/1.3 {MONO}; letter-spacing: .04em;
  text-transform: uppercase; }}
.bvb-frow {{ display: grid; grid-template-columns: 44px minmax(0, 1fr) 140px auto; align-items: center;
  gap: 10px; padding: 12px; border-bottom: 1px solid var(--bvb-line);
  transition: background-color .15s; }}
.bvb-frow-text {{ font: 600 1rem/1.4 {TEXT}; color: var(--bvb-ink); }}
.bvb-frow-spark {{ width: 140px; height: 30px; display: block; }}
.bvb-frow-vals {{ font: 400 12.5px/1.4 {MONO}; font-variant-numeric: tabular-nums;
  text-align: right; white-space: nowrap; }}
[class*="st-key-bvbtap-find"]:hover .bvb-frow,
[class*="st-key-bvbtap-find"]:has(button:focus-visible) .bvb-frow {{
  background: color-mix(in srgb, var(--bvb-ink) 5%, transparent); }}
[class*="st-key-bvbtap-find"]:has(button:focus-visible) .bvb-frow {{
  outline: 2px solid var(--bvb-ink); outline-offset: -2px; }}
.stApp .bvb-ffoot {{ margin: 0; padding: 8px 12px; font: 400 .8rem/1.5 {TEXT}; color: var(--bvb-muted); }}
@media (max-width: 640px) {{
  .bvb-frow {{ grid-template-columns: 34px minmax(0, 1fr); }}
  .bvb-frow-spark {{ display: none; }}
  .bvb-frow-vals {{ grid-column: 2; text-align: left; }}
}}
/* The search bar: the box and its buttons read as one control. */
[class*="st-key-bvb-bar-"] {{ background: var(--bvb-card); border: 2px solid var(--bvb-ink);
  border-radius: 0; padding: .45rem .5rem .45rem .6rem;
  box-shadow: none; }}
[class*="st-key-bvb-bar-"] [data-testid="stTextInputRootElement"] {{ border: none; background: transparent; }}
[class*="st-key-bvb-bar-"] input {{ font-size: 1.05rem; }}
/* Folded sections (What matched): our card colors, not Streamlit's default. */
.stApp [data-testid="stExpander"] details {{ background: var(--bvb-card); border-color: var(--bvb-rule);
  border-radius: 0; }}
.stApp [data-testid="stExpander"] summary {{ background: transparent; color: var(--bvb-ink); }}
/* What matched: secondary text, links included (still underlined), nothing bold. */
.st-key-bvb-matched, .st-key-bvb-matched :is(p, li, a, a:visited, span, summary) {{
  color: var(--bvb-muted) !important; font-weight: 400; }}
.st-key-bvb-matched a {{ text-decoration-color: var(--bvb-line); }}
/* No "Press Enter to apply" hint under or beside text boxes (Nov 10 feedback). */
[data-testid="InputInstructions"] {{ display: none; }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stBaseButton-primary"] {{ background: var(--bvb-ink); border-color: var(--bvb-ink);
  color: var(--bvb-page); border-radius: 0; font-weight: 600; }}
:is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"]) [data-testid="stBaseButton-primary"]:hover {{ opacity: .88; color: var(--bvb-page); }}
@media (max-width: 640px) {{
  [class*="st-key-bvb-bar-"] [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; gap: .5rem; }}
  [class*="st-key-bvb-bar-"] [data-testid="stColumn"] {{ min-width: 0 !important; flex: 1 1 0 !important; }}
  [class*="st-key-bvb-bar-"] [data-testid="stColumn"]:first-child {{ flex: 1 1 100% !important; }}
}}

/* Page titles (Categories, a table) */
.bvb-page-title {{ font-family: {DISPLAY} !important; font-weight: 800; font-size: 2.4rem;
  font-variation-settings: "wdth" 122;
  letter-spacing: -0.02em; color: var(--bvb-ink); margin: .5rem 0 .3rem; padding: 0; }}
.bvb-note {{ font: 400 .85rem/1.5 {TEXT}; color: var(--bvb-muted); margin: 0; }}

/* Categories grid: a tile per category, the whole tile clickable (bvbtap-cat-*). */
.bvb-ctile {{ padding: 14px 16px; height: 100%; display: flex; flex-direction: column; }}
.bvb-ctile-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }}
.bvb-ctile-name {{ font: 750 1.05rem/1.25 {DISPLAY}; font-variation-settings: "wdth" 112;
  color: var(--bvb-ink); }}
.bvb-ctile-count {{ font: 500 11px/1.4 {MONO}; letter-spacing: .04em; text-transform: uppercase;
  color: var(--bvb-muted); margin-top: 4px; }}
.bvb-ctile-spark {{ width: 96px; height: 36px; flex: none; display: block; }}
.bvb-ctile-gap {{ margin-top: auto; padding-top: .6rem; border-top: 1px solid var(--bvb-line);
  font: 400 .85rem/1.45 {TEXT}; color: var(--bvb-ink); }}
.bvb-ctile-head + .bvb-ctile-gap {{ margin-top: .8rem; }}
.bvb-ctile-all {{ border-style: dashed; justify-content: center; }}
.bvb-ctile-all .bvb-ctile-name {{ color: var(--bvb-build-text); }}
@media (min-width: 641px) {{
  .st-key-bvb-grid [data-testid="stHorizontalBlock"] {{ align-items: stretch; }}
  .st-key-bvb-grid [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {{ height: 100%; }}
  .st-key-bvb-grid [data-testid="stColumn"] [data-testid="stLayoutWrapper"],
  .st-key-bvb-grid [class*="st-key-bvbtap-cat"] {{ flex: 1 1 auto; }}
  .st-key-bvb-grid [class*="st-key-bvbtap-cat"] .stHtml {{ height: 100%; }}
}}

/* The topic page's header (Nov 10): back line, name and "?", terms chip and range. */
.st-key-bvb-topichead {{ border-bottom: 2px solid var(--bvb-ink); padding-bottom: .6rem;
  margin-bottom: .4rem; }}
.st-key-bvb-crumbs [data-testid="stPageLink"] p {{ color: var(--bvb-build-text); font: 500 12px/1.4 {MONO};
  letter-spacing: .04em; text-transform: uppercase; }}
.st-key-bvb-range [data-testid="stSelectbox"] * {{ font-family: {MONO}; font-size: 13px; }}
.st-key-bvb-units [data-testid="stCaptionContainer"] p {{ font: 400 11.5px/1.4 {MONO}; letter-spacing: .02em; }}
.st-key-bvb-crumbs [data-testid="stElementContainer"] + [data-testid="stElementContainer"]::before {{
  content: "›"; color: var(--bvb-muted); margin: 0 .1rem 0 -.2rem; align-self: center; }}
.st-key-bvb-crumbs [data-testid="stElementContainer"] {{ flex-direction: row; display: flex; }}
.bvb-topic {{ font-family: {DISPLAY} !important; font-weight: 800; color: var(--bvb-ink); overflow-wrap: anywhere;
  font-variation-settings: "wdth" 122;
  font-size: clamp(2.1rem, 4vw, 2.9rem); line-height: 1.05; letter-spacing: -0.02em;
  margin: 0; padding: 0; }}
.st-key-how_this_works button {{ border-radius: 0; min-height: 0; padding: .15rem .7rem; }}
/* No page icons in link lines, and no dropdown arrow on the "?" (it's a help button). */
:is(.st-key-bvb-crumbs, .st-key-bvb-home) [data-testid="stPageLink"] [data-testid="stIconMaterial"],
.st-key-how_this_works button [data-testid="stIconMaterial"] {{ display: none; }}
.st-key-edit_search button {{ border-radius: 0; }}
.stApp [data-testid="stPopoverButton"] {{ background: transparent; border-color: var(--bvb-rule);
  color: var(--bvb-ink); }}
.stApp [data-testid="stPopoverButton"]:hover {{ border-color: var(--bvb-ink); color: var(--bvb-ink); }}
/* Pop-ups render outside .stApp: our colors, and room for the whole search bar. */
[data-testid="stPopoverBody"] {{ background: var(--bvb-page); border: 1px solid var(--bvb-rule); border-radius: 0;
  color: var(--bvb-ink); }}
/* The Custom time range dialog (outside .stApp too): the same square, ruled box. */
[data-testid="stDialog"] [role="dialog"] {{ background: var(--bvb-page); border: 1px solid var(--bvb-rule);
  border-radius: 0; color: var(--bvb-ink); box-shadow: none; }}
[data-testid="stDialog"] [role="dialog"] :is(h1, h2, h3, h4, label) {{ color: var(--bvb-ink); }}
[data-testid="stDialog"] [role="dialog"] [data-testid="stMarkdownContainer"] p {{ color: var(--bvb-ink); }}
[data-testid="stDialog"] [role="dialog"] [data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"] p {{
  color: var(--bvb-page); }}
[data-testid="stPopoverBody"]:has(.st-key-bvb-bar-edit_terms) {{ width: min(44rem, 94vw); max-width: none; }}
.st-key-bvb-controls .st-key-bvb-range {{ width: 13rem; }}
/* Tables */
.stApp [data-testid="stButtonGroup"] button {{ border-radius: 0; background: var(--bvb-card);
  border-color: var(--bvb-rule); color: var(--bvb-ink); }}
.stApp [data-testid="stButtonGroup"] button:hover {{ border-color: var(--bvb-ink); color: var(--bvb-ink); }}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] {{ background: var(--bvb-ink);
  border-color: var(--bvb-ink); color: var(--bvb-page); }}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"] * {{ color: var(--bvb-page); }}
.stApp a, .stApp a:visited {{ color: var(--bvb-build-text); text-decoration-thickness: 1px;
  text-underline-offset: 2px; }}
/* The table (Dec 17): one ruled panel, rows split by hairlines, numbers in mono. */
.st-key-bvb-table {{ border: 1px solid var(--bvb-rule); background: var(--bvb-card); }}
.st-key-bvb-table, .st-key-bvb-table [data-testid="stVerticalBlock"] {{ gap: 0 !important; }}
.bvb-row {{ display: grid; grid-template-columns: minmax(0, 1.6fr) 76px .7fr .7fr 1.4fr .6fr;
  gap: .75rem; align-items: center; padding: .6rem .8rem; border-radius: 0;
  font: 400 .95rem/1.3 {TEXT}; color: var(--bvb-ink); background: transparent;
  border-bottom: 1px solid var(--bvb-line); }}
.bvb-row :is(.bvb-talk, .bvb-build), .bvb-row-stories {{ font-family: {MONO};
  font-variant-numeric: tabular-nums; font-size: .88rem; }}
.bvb-row-head .bvb-row-stories {{ font: inherit; }}
.st-key-bvb-table > :last-child .bvb-row {{ border-bottom: none; }}
.bvb-row-head {{ border-bottom-color: var(--bvb-rule); padding-bottom: .45rem;
  font: 500 11px/1.3 {MONO}; letter-spacing: .04em; text-transform: uppercase;
  color: var(--bvb-muted); }}
.bvb-row-topic {{ font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.bvb-row-cat {{ display: block; font-weight: 400; font-size: .78rem; color: var(--bvb-muted);
  overflow: hidden; text-overflow: ellipsis; }}
.bvb-row-spark {{ width: 72px; height: 24px; display: block; }}
.bvb-row .bvb-signal {{ font-size: .85rem; color: var(--bvb-muted); }}
.bvb-row-stories {{ text-align: right; color: var(--bvb-muted); }}
.bvb-row-thin, .bvb-row-thin .bvb-talk, .bvb-row-thin .bvb-build {{ color: var(--bvb-muted); }}
[class*="st-key-bvbtap-row"]:hover .bvb-row,
[class*="st-key-bvbtap-row"]:has(button:focus-visible) .bvb-row {{
  background: color-mix(in srgb, var(--bvb-ink) 5%, transparent); }}
[class*="st-key-bvbtap-row"]:has(button:focus-visible) .bvb-row {{
  outline: 2px solid var(--bvb-ink); outline-offset: -2px; }}
@media (max-width: 480px) {{
  .bvb-row {{ grid-template-columns: minmax(0, 1.3fr) .8fr .8fr 1.3fr; gap: .5rem;
    padding: .55rem .6rem; font-size: .88rem; }}
  .bvb-row-stories, .bvb-row > span:nth-child(2) {{ display: none; }}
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
[class*="st-key-bvbtap-"] .bvb-card {{ transition: border-color .15s, background-color .15s; }}
[class*="st-key-bvbtap-"]:hover .bvb-card,
[class*="st-key-bvbtap-"]:has(button:focus-visible) .bvb-card {{
  border-color: var(--bvb-ink); outline: 1px solid var(--bvb-ink); outline-offset: -2px; }}
/* Result page redesign (Nov 6): on wide screens every card in a keyed row is as tall as the
   tallest one (heights follow content, never fixed). Streamlit stacks columns under 640px.
   Dec 17: the rows are the tile row and the exhibit pairs (two to a row in drawn order). */
@media (min-width: 641px) {{
  :is(.st-key-bvb-tiles, [class*="st-key-bvb-exrow"]) [data-testid="stHorizontalBlock"] {{
    align-items: stretch; }}
  :is(.st-key-bvb-tiles, [class*="st-key-bvb-exrow"]) [data-testid="stColumn"]
    > [data-testid="stVerticalBlock"] {{ height: 100%; }}
  /* Streamlit 1.65 wraps each card in a stLayoutWrapper that doesn't grow; let it. */
  :is(.st-key-bvb-tiles, [class*="st-key-bvb-exrow"]) [data-testid="stColumn"] [data-testid="stLayoutWrapper"]:has([class*="st-key-bvbcard"]),
  :is(.st-key-bvb-tiles, [class*="st-key-bvb-exrow"]) [data-testid="stColumn"] [class*="st-key-bvbcard"] {{
    flex: 1 1 auto; }}
}}
/* The tile row (Dec 17): four across beside the rail, so readouts shrink and wrap, never clip.
   white-space: normal, not overflow-wrap: anywhere, so "246 → 412" breaks at a space, never
   inside a number. Between phone and wide screens the tiles go two across. */
.st-key-bvb-tiles [data-testid="stMetricValue"] {{ font-size: clamp(1.35rem, 1.9vw, 1.85rem); }}
.st-key-bvb-tiles :is([data-testid="stMetricValue"], [data-testid="stMetricLabel"]) :is(div, p) {{
  white-space: normal; overflow: visible; text-overflow: clip; }}
@media (min-width: 641px) and (max-width: 1279px) {{
  .st-key-bvb-tiles [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; row-gap: 1rem; }}
  .st-key-bvb-tiles [data-testid="stColumn"] {{ flex: 1 1 calc(50% - 1rem) !important;
    min-width: calc(50% - 1rem) !important; }}
}}

/* The report (Dec 17, docs/specs/2026-12-17-report-structure-design.md). The contents rail
   is the topic page's first column, pinned while the page scrolls. Sticky works only on the
   column itself (.stMain is the scroll container), and the rail scrolls inside itself if a
   long overview would push its bottom off the window. */
[data-testid="stColumn"]:has(.st-key-bvb-rail) {{ position: sticky; top: 4rem; align-self: flex-start;
  flex: 0 0 200px !important; width: 200px !important; min-width: 0; max-height: calc(100vh - 5rem);
  overflow-y: auto; }}
[data-testid="stColumn"]:has(.st-key-bvb-rail) + [data-testid="stColumn"] {{ flex: 1 1 0 !important;
  width: auto !important; min-width: 0; }}
/* No result (a warning, say): no links, so no empty rail. */
[data-testid="stColumn"]:has(.st-key-bvb-rail):not(:has(.bvb-rail)) {{ display: none; }}
.bvb-rail {{ display: flex; flex-direction: column; }}
.stApp .bvb-rail a {{ display: flex; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--bvb-line);
  font: 500 11px/1.3 {MONO}; letter-spacing: .04em; text-transform: uppercase;
  color: var(--bvb-muted); text-decoration: none; }}
.stApp .bvb-rail a b {{ color: var(--bvb-ink); font-weight: 500; }}
.stApp .bvb-rail a:hover {{ color: var(--bvb-ink); border-bottom-color: var(--bvb-ink); }}
/* Section labels ("EXHIBIT 01 · TREND"), each with a ruled line, and the anchors the rail
   jumps to, clear of Streamlit's fixed top bar. */
.bvb-exl {{ display: flex; gap: 12px; align-items: center; margin: .8rem 0 0;
  font: 500 11px/1.3 {MONO}; letter-spacing: .04em; text-transform: uppercase; color: var(--bvb-muted); }}
.bvb-exl::after {{ content: ""; flex: 1; border-top: 1px solid var(--bvb-ink); }}
.bvb-exl, .bvb-anchor {{ scroll-margin-top: 4.5rem; }}
.stApp .bvb-src {{ margin: .2rem 0 0; padding-top: .4rem; border-top: 1px solid var(--bvb-line);
  font: 400 11px/1.45 {MONO}; letter-spacing: .02em; color: var(--bvb-muted); }}
/* 00 · Key takeaways (Task 7): a ruled box, a mono header, numbered rows in Archivo. The
   number badges (.bvb-no) are shared with Home's findings. */
.bvb-tk {{ background: var(--bvb-card); border: 1px solid var(--bvb-ink); }}
.bvb-tk-hd {{ display: flex; justify-content: space-between; gap: 12px; padding: 8px 12px;
  border-bottom: 1px solid var(--bvb-ink); font: 500 11px/1.3 {MONO}; letter-spacing: .04em;
  text-transform: uppercase; color: var(--bvb-ink); }}
.bvb-tk-hd span + span {{ color: var(--bvb-muted); }}
.bvb-tk-row {{ display: grid; grid-template-columns: 44px minmax(0, 1fr); align-items: start;
  padding: 12px; border-bottom: 1px solid var(--bvb-line); }}
.bvb-tk-row:last-child {{ border-bottom: none; }}
.stApp .bvb-tk-row p {{ margin: 0; font: 400 1rem/1.5 {TEXT}; color: var(--bvb-ink); }}
.bvb-no {{ display: inline-flex; align-items: center; justify-content: center; width: 26px;
  height: 26px; font: 500 12px/1 {MONO}; background: var(--bvb-ink); color: var(--bvb-card); }}
/* Exhibit 01's callouts: Plotly draws each label's box in one fixed color (it can't read the
   mode), so the box takes the card color here; the arrow and border keep the line color. Only
   callouts have a filled box: the line-end labels' boxes stay see-through. */
.st-key-bvbcard-chart g.annotation rect.bg {{ fill: var(--bvb-card) !important; }}
/* The rail's About box: the topic overview, its text capped at about 8 lines until More. */
.st-key-bvb-rail .bvb-ov {{ margin-top: 1.4rem; border-top: 2px solid var(--bvb-ink); padding-top: .6rem; }}
.bvb-ov-tag {{ margin-bottom: .45rem; }}
.bvb-ov-title {{ font-family: {DISPLAY} !important; font-weight: 700; font-size: 1.05rem;
  font-variation-settings: "wdth" 104; letter-spacing: -0.01em; line-height: 1.25;
  margin: 0 0 .4rem; padding: 0; color: var(--bvb-ink); }}
.bvb-ov-text {{ margin: 0 0 .4rem; font-size: 13px; line-height: 1.5; color: var(--bvb-ink);
  display: -webkit-box; -webkit-line-clamp: 8; -webkit-box-orient: vertical; overflow: hidden; }}
.stApp .bvb-ov-more {{ display: inline-block; cursor: pointer; font: 500 11px/1.3 {MONO};
  letter-spacing: .04em; text-transform: uppercase; color: var(--bvb-ink);
  border-bottom: 1px solid var(--bvb-rule); }}
.bvb-ov-toggle {{ display: none; }}
.bvb-ov-toggle:checked ~ .bvb-ov-text, .bvb-ov-short {{ display: block; -webkit-line-clamp: unset; }}
.bvb-ov-toggle:checked ~ .bvb-ov-more {{ display: none; }}
.bvb-ov-src {{ margin: .5rem 0 0; font-size: .75rem; font-style: italic; color: var(--bvb-muted); }}
/* The phone standfirst under the topic name: the overview's first sentence, More for the rest. */
.stElementContainer:has(.bvb-stand) {{ display: none; }}
.stApp .bvb-stand-text {{ margin: .1rem 0 .3rem; font: 400 1rem/1.5 {TEXT}; color: var(--bvb-muted); }}
.bvb-stand-tag {{ font: 500 11px/1 {MONO}; letter-spacing: .04em; text-transform: uppercase;
  color: var(--bvb-muted); border: 1px solid var(--bvb-rule); padding: 1px 6px; margin-right: 8px;
  vertical-align: 2px; }}
.bvb-stand-toggle, .bvb-stand-rest {{ display: none; }}
.bvb-stand-toggle:checked + .bvb-stand-text .bvb-stand-rest {{ display: inline; }}
.bvb-stand-toggle:checked + .bvb-stand-text .bvb-stand-more {{ display: none; }}
.stApp .bvb-stand-more {{ cursor: pointer; font: 500 11px/1.3 {MONO}; letter-spacing: .04em;
  text-transform: uppercase; color: var(--bvb-ink); border-bottom: 1px solid var(--bvb-rule); }}
.stApp .bvb-stand-src {{ font-size: .78rem; font-style: italic; }}
@media (max-width: 899px) {{
  [data-testid="stColumn"]:has(.st-key-bvb-rail) {{ display: none; }}
  .stElementContainer:has(.bvb-stand) {{ display: block; }}
}}
/* Who's building with it: each name on its own line above its bar; names never truncate. */
.bvb-who-row {{ margin: 9px 0; font-size: .82rem; }}
.bvb-who-name {{ overflow-wrap: anywhere; }}
.bvb-who-name a {{ color: var(--bvb-build-text); text-decoration: none; }}
.bvb-who-track {{ display: flex; align-items: center; gap: 6px; margin-top: 3px;
  color: var(--bvb-muted); font-variant-numeric: tabular-nums; }}
.bvb-who-bar {{ height: 12px; border-radius: 0; min-width: 2px; background: var(--bvb-build); }}
.bvb-who-bar.bvb-who-rest {{ background: var(--bvb-muted); opacity: .45; }}
/* Repos that stuck (Dec 11; Exhibit 02 since Dec 17): its legend under the title, then a
   column per start year with no y-axis. A column's hover (or focus, a tap on phones) shows
   its numbers. */
.bvb-stuck-legend {{ display: flex; flex-wrap: wrap; justify-content: flex-start; gap: 2px 12px;
  font: 400 11px/1.4 {MONO}; color: var(--bvb-muted); }}
.bvb-stuck-key {{ display: inline-block; width: 10px; height: 10px; border-radius: 0;
  background: var(--bvb-build); margin-right: 5px; vertical-align: -1px; }}
.bvb-stuck-key.bvb-stuck-key-typ {{ width: 14px; height: 2px; border-radius: 0;
  background: var(--bvb-ink); vertical-align: 3px; }}
/* No gap between columns, so the baseline runs unbroken; the bars are narrower than their columns. */
.bvb-stuck, .bvb-stuck-early {{ display: flex; }}
.bvb-stuck {{ margin-top: .4rem; }}
.bvb-stuck-early {{ position: relative; }}
.bvb-stuck-col {{ flex: 1 1 0; min-width: 0; position: relative; outline: none; cursor: default; }}
.bvb-stuck-plot {{ position: relative; height: 84px; border-bottom: 1px solid var(--bvb-muted);
  display: flex; align-items: flex-end; justify-content: center; }}
.bvb-stuck-bar {{ width: min(62%, 34px); background: var(--bvb-build); border-radius: 0; }}
.bvb-stuck-typ {{ position: absolute; left: 50%; transform: translate(-50%, 1px); height: 2px;
  width: calc(min(62%, 34px) + 10px); background: var(--bvb-ink); }}
.bvb-stuck-none {{ color: var(--bvb-muted); font-size: .8rem; margin-bottom: 3px; }}
.bvb-stuck-year {{ margin-top: 3px; text-align: center; font: 500 11px/1.6 {MONO};
  color: var(--bvb-muted); font-variant-numeric: tabular-nums; }}
.bvb-stuck-early-label {{ position: absolute; left: 0; right: 0; bottom: 1.9rem; text-align: center;
  font: italic 500 .72rem/1.2 {TEXT}; color: var(--bvb-muted); pointer-events: none; }}
.bvb-stuck-tip {{ display: none; position: absolute; bottom: calc(100% + 6px); left: 50%;
  transform: translateX(-50%); white-space: nowrap; padding: 6px 9px; border-radius: 0;
  background: var(--bvb-ink); color: var(--bvb-page); font: 500 .75rem/1.4 {TEXT};
  z-index: 5; pointer-events: none; }}
.bvb-stuck-col:hover .bvb-stuck-tip, .bvb-stuck-col:focus .bvb-stuck-tip {{ display: block; }}
.bvb-stuck > .bvb-stuck-col:first-child .bvb-stuck-tip {{ left: 0; transform: none; }}
.bvb-stuck > .bvb-stuck-col:last-child .bvb-stuck-tip,
.bvb-stuck-early > .bvb-stuck-col:last-of-type .bvb-stuck-tip {{ left: auto; right: 0; transform: none; }}
.bvb-stuck-col:focus-visible .bvb-stuck-plot {{ outline: 2px solid var(--bvb-build); outline-offset: 2px; }}
</style>"""


def inject() -> None:
    """Add the site's CSS, the theme script, and the backdrop (once per run; no visible slots)."""
    st.html(CSS)
    st.html(THEME_SYNC, unsafe_allow_javascript=True)
    st.html(BACKDROP, unsafe_allow_javascript=True)
