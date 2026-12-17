# The Instrument Look (Redesign Step 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle the whole site (Home, Categories, topic page, Our data, pop-ups) in direction F's bench-instrument look, in light and dark, so it stops reading as AI-made.

**Architecture:** All styling stays in `app/style.py` (CSS built from the `LIGHT`/`DARK` dicts with `light-dark()`), copy in `app/landing.py` and `app/streamlit_app.py`, chart styling in the Plotly calls in `app/streamlit_app.py`. One new pure helper, `view.ahead_runs`, decides where the main chart's shading changes color. No data, search, or metric code changes.

**Tech Stack:** Python 3, Streamlit 1.65, Plotly, pytest. Fonts self-hosted as TTF in `app/static/fonts/`.

**Spec:** `docs/specs/2026-12-17-instrument-look-design.md` (mockup: `docs/specs/assets/2026-12-17-redesign-directions.html`, tab F, light and dark).

## Global Constraints

- Fonts: **Archivo** (variable, `wdth` and `wght` axes) for headlines and text; **IBM Plex Mono** 400/500/600 for numbers, labels, buttons, nav, axis ticks. No Fraunces, no Inter anywhere in the app.
- Colors (light / dark): page #EEF0EF / #111416 · card #FFFFFF / #171B1E · ink #121417 / #E6EAEC · muted #59606A / #9AA3AA · line #DCE0E1 / #252B2F · rule #121417 / #3A4247 · grid rgba(18,20,23,.045) / rgba(230,235,238,.035) · talk #D37E01 / #D37E01 · build #6263E4 / #7575E9 · talk_text #9A5A00 / #D37E01 · build_text #4943C1 / #7D7EF3 · chip #E4E7E8 / #1F2427.
- Every text color ≥ 4.5:1 on `page` and `card` in both modes; chart line colors ≥ 3:1 on both cards.
- Border-radius 0 everywhere in our CSS; no box shadows.
- Labels: IBM Plex Mono, uppercase, 11px, letter-spacing .04em.
- Copy: tagline "Is anyone actually building it?"; Home sentence "Type a technology. We measure how much Hacker News talks about it against how much GitHub builds it, every month since 2015."; submit button "Measure →"; "Suggest terms" and "Suggested for" with no ✦; wordmark "Buzz vs. Build".
- Main chart shading: one opacity, `RIBBON_ALPHA = 0.16`, both modes; none in the building-only view. Baseline at 100: solid 1px `NEUTRAL`.
- No `[theme]` section in `.streamlit/config.toml` (it turns off automatic dark mode).
- CLAUDE.md rules hold: ask before downloading the font files; no pushes; one logical change per commit; run `pytest` before each commit.
- Work on a new branch `redesign-look` cut from `deploy`. Leave untracked files alone.

## Review Focus

1. **Menu theme differs from the device** (Dark chosen in Streamlit's menu on a light laptop): the page, pop-ups, typed text, and charts must all be dark; only the logo's wordmark may follow the device (known limit). Checked in Task 7's screenshots.
2. **Phone width (375px):** the wide headline wraps without overflow, the search bar's buttons wrap under the box (existing media query), table rows still wrap long names. Checked in Task 7.
3. **Lines that cross often** (e.g. `rust`): the shading must switch color at each crossing with no gaps or overlaps. Pinned by `test_ahead_runs_switch_at_each_crossing` in Task 5.
4. **Building-only topics** (one line): no shading drawn. Pinned by `test_ahead_runs_empty_without_both_lines` in Task 5 and checked in Task 7.
5. **Wider headline font:** Archivo's wide cut is about 20% wider than Fraunces; long topic names in the topic header and Categories table must wrap, not clip. Checked in Task 7 with "Humanoid robots" and "Retrieval-augmented generation".

---

### Task 1: Fonts

**Files:**
- Create: `app/static/fonts/Archivo-Variable.ttf`, `app/static/fonts/OFL-Archivo.txt`, `app/static/fonts/IBMPlexMono-Regular.ttf`, `app/static/fonts/IBMPlexMono-Medium.ttf`, `app/static/fonts/IBMPlexMono-SemiBold.ttf`, `app/static/fonts/OFL-IBMPlexMono.txt`
- Delete: `app/static/fonts/Fraunces-Variable.ttf`, `app/static/fonts/OFL-Fraunces.txt`, `app/static/fonts/Inter-Variable.ttf`, `app/static/fonts/OFL-Inter.txt`
- Modify: `app/style.py` (font constants and `@font-face` rules)
- Test: `tests/test_style.py`

**Interfaces:**
- Produces: `style.DISPLAY = '"Archivo", "Helvetica Neue", Arial, sans-serif'` (headlines; wide cut applied per rule with `font-variation-settings: "wdth" N`), `style.TEXT` (same family, normal width), `style.MONO = '"IBM Plex Mono", ui-monospace, Menlo, monospace'`, `style.PLOT_FONT = '"IBM Plex Mono", monospace'`. `SERIF` and `SANS` are removed; every use moves to `DISPLAY`/`TEXT`/`MONO`.

- [ ] **Step 1: Ask the owner to approve the download**, naming the source: the `google/fonts` GitHub repo, `ofl/archivo/Archivo[wdth,wght].ttf` and `ofl/archivo/OFL.txt`; `ofl/ibmplexmono/IBMPlexMono-Regular.ttf`, `-Medium.ttf`, `-SemiBold.ttf`, and `ofl/ibmplexmono/OFL.txt`. Check each URL answers 200 first (`curl -sI`), and report sizes.

- [ ] **Step 2: Write the failing test**

```python
def test_fonts_are_archivo_and_plex_mono():
    from pathlib import Path
    from app.style import CSS, PLOT_FONT
    fonts = Path(__file__).resolve().parents[1] / "app" / "static" / "fonts"
    for name in ("Archivo-Variable.ttf", "IBMPlexMono-Regular.ttf", "IBMPlexMono-Medium.ttf",
                 "IBMPlexMono-SemiBold.ttf", "OFL-Archivo.txt", "OFL-IBMPlexMono.txt"):
        assert (fonts / name).exists()
    assert 'url("/app/static/fonts/Archivo-Variable.ttf")' in CSS
    assert 'url("/app/static/fonts/IBMPlexMono-Medium.ttf")' in CSS
    import re
    assert "Fraunces" not in CSS and not re.search(r"\bInter\b", CSS)
    assert not list(fonts.glob("Fraunces*")) and not list(fonts.glob("Inter*"))
    assert PLOT_FONT.startswith('"IBM Plex Mono"')
```

- [ ] **Step 3: Run it to see it fail:** `pytest tests/test_style.py::test_fonts_are_archivo_and_plex_mono -v` → FAIL (files missing).
- [ ] **Step 4: Download the approved files** into `app/static/fonts/` under the names above; delete the Fraunces and Inter files. Archivo's `@font-face` declares `font-weight: 100 900; font-stretch: 62% 125%;`; each Plex Mono file gets its own `@font-face` with its weight. All use `font-display: swap`.
- [ ] **Step 5: Replace `SERIF`/`SANS` with `DISPLAY`/`TEXT`/`MONO`** in `app/style.py`; set `PLOT_FONT`. Headline rules (`.bvb-tagline`, `.bvb-topic`, `.bvb-page-title`, `h1–h3`, `.bvb-ov-title`, metric values) use `DISPLAY`; body uses `TEXT`.
- [ ] **Step 6: Run `pytest`** → all pass (update any test that named `SERIF`/`SANS`).
- [ ] **Step 7: Commit** `git add app/static/fonts app/style.py tests/test_style.py` · `git commit -m "Replace Fraunces and Inter with Archivo and IBM Plex Mono"`

### Task 2: Palette and graph paper

**Files:**
- Modify: `app/style.py` (`LIGHT`, `DARK`, page background rule)
- Test: `tests/test_style.py`

**Interfaces:**
- Produces: `LIGHT`/`DARK` with keys `page, card, ink, muted, line, rule, grid, talk, build, talk_text, build_text, chip` (values in Global Constraints); CSS variables `--bvb-rule`, `--bvb-grid` from the existing `_variables()`.

- [ ] **Step 1: Write the failing tests** (replace `test_light_mode_uses_the_approved_colors`):

```python
def test_both_modes_use_the_approved_colors():
    # Dec 17 instrument look: cool graph paper, not cream or warm charcoal.
    assert LIGHT["page"] == "#EEF0EF" and LIGHT["card"] == "#FFFFFF" and LIGHT["ink"] == "#121417"
    assert LIGHT["talk_text"] == "#9A5A00" and LIGHT["build_text"] == "#4943C1"
    assert DARK["page"] == "#111416" and DARK["card"] == "#171B1E" and DARK["ink"] == "#E6EAEC"
    assert LIGHT["talk"] == DARK["talk"] == "#D37E01" and LIGHT["build"] == "#6263E4"
    assert set(LIGHT) == set(DARK) and {"rule", "grid"} <= set(LIGHT)

def test_page_is_graph_paper():
    from app.style import CSS
    assert "linear-gradient(var(--bvb-grid) 1px, transparent 1px)" in CSS
    assert "linear-gradient(90deg, var(--bvb-grid) 1px, transparent 1px)" in CSS
    assert "background-size: 16px 16px" in CSS
    for old in ("#FFFFF9", "#1A1917", "#FAF9F6"):
        assert old not in CSS
```

- [ ] **Step 2: Run them to see them fail:** `pytest tests/test_style.py -k "approved_colors or graph_paper" -v` → FAIL.
- [ ] **Step 3: Set the new values** in `LIGHT`/`DARK`; add the grid background to the `.stApp` rule (keep `background-color: var(--bvb-page)`). The existing `test_text_is_readable` and `test_chart_colors_read_in_both_modes` now guard contrast.
- [ ] **Step 4: Run `pytest tests/test_style.py -v`** → all pass. (`NEUTRAL` #898781 stays: about 3.6:1 on the light card and 4.8:1 on the dark card.)
- [ ] **Step 5: Commit** `git commit -am "Switch to the instrument palette with a graph-paper page"`

### Task 3: Square, ruled components and the nav

**Files:**
- Modify: `app/style.py` (every rule with `border-radius`, `box-shadow`, card borders, labels, buttons, nav), `app/streamlit_app.py:1010-1013` (drop the `icon=` on `HOME`, `CATEGORIES`, `OUR_DATA`)
- Test: `tests/test_style.py`

**Interfaces:**
- Consumes: `--bvb-rule`, `--bvb-line`, `MONO` from Tasks 1–2.
- Produces: CSS class `.bvb-label` (mono uppercase label) reused by Tasks 4 and 6.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_corner_is_square_and_nothing_floats():
    import re
    from app.style import CSS
    radii = re.findall(r"border-radius:\s*([^;]+);", CSS)
    assert radii and all(r.strip() in ("0", "0px") for r in radii)
    assert all(v.strip() == "none" for v in re.findall(r"box-shadow:\s*([^;]+);", CSS))

def test_cards_are_ruled_and_labels_are_mono():
    from app.style import CSS
    assert ".bvb-card { background: var(--bvb-card); border: 1px solid var(--bvb-rule);" in CSS
    label = CSS[CSS.index(".bvb-label {"):]
    label = label[:label.index("}")]
    assert "IBM Plex Mono" in label and "uppercase" in label and ".04em" in label
```

- [ ] **Step 2: Run them to see them fail** → FAIL.
- [ ] **Step 3: Restyle in `app/style.py`:** set every `border-radius` to 0 and remove the shadows (search bar, clickable cards); cards, keyed `bvbcard-*` boxes, expander, pop-ups, inputs, select box use `1px solid var(--bvb-rule)`; inner dividers use `--bvb-line`; `.bvb-label` and the table header row become mono uppercase 11px .04em; primary buttons `ink` fill with `page` text, secondary transparent with a `rule` border, both mono uppercase 12–13px; links unchanged. Top nav: find Streamlit 1.65's top-nav selectors in the running app (browser inspector), set mono uppercase 12px, `muted`, and the current page `ink` with a 2px `ink` underline.
- [ ] **Step 4: Remove the nav icons** (`icon=` on the three visible `st.Page`s).
- [ ] **Step 5: Run `pytest`** → all pass.
- [ ] **Step 6: Commit** `git commit -am "Square, ruled panels, mono labels, and a plain top nav"`

### Task 4: Logo, Home, and copy

**Files:**
- Modify: `app/static/logo.svg`, `app/landing.py` (`TAGLINE`, `tagline_html()`), `app/streamlit_app.py` (`show_bar`, `show_suggestions` title, docstrings at 623, 815, 830), `app/view.py:329,470` (✦ in How this works and Our data text), `app/style.py` (Home rules)
- Test: `tests/test_landing.py`, `tests/test_app.py:293,532,801,804,1073`, `tests/test_style.py`

**Interfaces:**
- Produces: `landing.TAGLINE = "Is anyone actually building it?"` (a str, was a tuple); `landing.LEDE` (the Home sentence); `landing.tagline_html() -> str` with a `.bvb-channels` line, `<h1 class="bvb-tagline">`, `<p class="bvb-lede">`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_landing.py (replaces test_tagline_keeps_the_lede)
def test_home_hero_has_channels_tagline_and_one_sentence():
    html = landing.tagline_html()
    assert "CH1 · Talk · Hacker News stories" in html and "CH2 · Build · GitHub pushes" in html
    assert '<h1 class="bvb-tagline">Is anyone actually building it?</h1>' in html
    assert ("Type a technology. We measure how much Hacker News talks about it against how much "
            "GitHub builds it, every month since 2015.") in html
    assert "Hype is noise" not in html and "Hacker News shows" not in html

# tests/test_style.py
def test_logo_is_two_squares_and_the_wordmark():
    from pathlib import Path
    svg = Path(__file__).resolve().parents[1].joinpath("app", "static", "logo.svg").read_text()
    assert svg.count("<rect") == 2 and "<circle" not in svg
    assert "Buzz vs. Build" in svg and "Archivo" in svg
```

In `tests/test_app.py`: line 801 expects the new tagline; 804 expects `["Measure →"]`; 1073 expects `["Suggest terms", "Measure →"]`; 293 checks `"Suggest terms"`; 532 checks the new tagline is absent there. Add `assert "✦" not in html_text(at)` to the Home test.

- [ ] **Step 2: Run them to see them fail:** `pytest tests/test_landing.py tests/test_app.py tests/test_style.py -v` → the new tests FAIL.
- [ ] **Step 3: Rewrite `logo.svg`:** two 14px squares (amber `#D37E01`, then indigo `#6263E4` overlapping by 6px with `fill-opacity="0.92"`), wordmark in Archivo weight 800 wide (`font-stretch: 118%`), colors `#121417` / `#E6EAEC` by `prefers-color-scheme` as today. Keep `test_logo_uses_the_line_colors` passing.
- [ ] **Step 4: Update the copy** in `landing.py`, the bar labels (`"Suggest terms"`, `"Measure →"`), the suggestion panel title, the docstrings, and the two ✦ mentions in `view.py`.
- [ ] **Step 5: Home CSS:** `.st-key-bvb-home` max-width 45rem (720px), text left-aligned; `.bvb-channels` mono uppercase 11.5px `muted`, each name led by an 18×2px line in `--bvb-talk` / `--bvb-build`; `.bvb-tagline` in `DISPLAY`, `font-variation-settings: "wdth" 116`, weight 780, `clamp(2.6rem, 6vw, 4.6rem)`, line-height .94, letter-spacing -.025em; `.bvb-lede` `TEXT` 1.15rem `muted`; the bar container 2px solid `--bvb-ink`, transparent box inside.
- [ ] **Step 6: Run `pytest`** → all pass.
- [ ] **Step 7: Commit** `git commit -am "New logo, tagline, and Home hero; drop the sparkle"`

### Task 5: Chart styling and the lead shading

**Files:**
- Modify: `app/view.py` (new `ahead_runs`), `app/streamlit_app.py` (`show_chart`, `RIBBON_ALPHA`, baseline), `app/style.py` (`.bvb-stuck-bar`, `.bvb-who-bar` square; already zero radius from Task 3)
- Test: `tests/test_view.py`, `tests/test_app.py`

**Interfaces:**
- Produces: `view.ahead_runs(talk: list[float], build: list[float]) -> list[tuple[int, int, str]]`: runs of month indexes `(first, last, leader)` with `leader` in `{view.HN, view.GH}`, consecutive runs sharing their boundary index so the shading has no gaps. A tie goes to the side that led before it; ties at the very start go to the first side that leads. Returns `[]` if either list is empty, they differ in length, or the lines tie everywhere.
- Produces: `RIBBON_ALPHA = 0.16` in `app/streamlit_app.py`.

- [ ] **Step 1: Write the failing tests**

```python
def test_ahead_runs_switch_at_each_crossing():
    talk = [100, 110, 105, 90, 80, 95]
    build = [100, 100, 108, 95, 85, 90]
    assert view.ahead_runs(talk, build) == [(0, 1, view.HN), (1, 4, view.GH), (4, 5, view.HN)]

def test_ahead_runs_one_side_ahead_throughout():
    assert view.ahead_runs([1, 2, 3], [0, 1, 2]) == [(0, 2, view.HN)]

def test_ahead_runs_empty_without_both_lines():
    assert view.ahead_runs([], [1.0, 2.0]) == [] and view.ahead_runs([1.0], [1.0, 2.0]) == []
```

(Index 0 is a tie at 100, so it joins the first leader, talk. Each run after the first starts at the previous run's last index.)

```python
def test_ahead_runs_ties_follow_the_previous_leader():
    assert view.ahead_runs([1, 3, 3, 1], [2, 2, 3, 2]) == [(0, 0, view.GH), (0, 2, view.HN), (2, 3, view.GH)]
    assert view.ahead_runs([5, 5], [5, 5]) == []
```

In `tests/test_app.py`, extend the existing main-chart test for a two-line result: the figure has `2 * len(view.ahead_runs(...))` extra fill traces with `fill="tonexty"`, fill colors `style.rgba(COLORS[leader], 0.16)`, and `hoverinfo="skip"`; and for a building-only result, no `tonexty` traces.

- [ ] **Step 2: Run them to see them fail:** `pytest tests/test_view.py -k ahead_runs -v` → FAIL (`ahead_runs` missing).
- [ ] **Step 3: Implement `ahead_runs`** in `app/view.py` with a docstring explaining shared boundaries.
- [ ] **Step 4: Draw the shading in `show_chart`** (two-line view only), before the lines so the lines sit on top: for each run, an invisible talk trace over `months[first:last+1]` and a build trace with `fill="tonexty"`, `fillcolor=style.rgba(COLORS[leader], RIBBON_ALPHA)`, `line_width=0`, `showlegend=False`, `hoverinfo="skip"`. Keep `hovermode="x unified"` showing only the two real lines. Change the 100 baseline to solid (`line_dash="solid"`, width 1, `NEUTRAL`).
- [ ] **Step 5: Run `pytest`** → all pass.
- [ ] **Step 6: Commit** `git commit -am "Shade the main chart by which side is ahead; mono chart font"`

### Task 6: Topic page, Categories, and Our data restyle

**Files:**
- Modify: `app/style.py` (topic header, tiles, overview card, Repos that stuck, who's building, Categories tiles and table, button groups, Our data)
- Test: `tests/test_style.py`

**Interfaces:**
- Consumes: `.bvb-label`, `DISPLAY`, `MONO`, the palette.

- [ ] **Step 1: Write the failing tests**

```python
def test_table_is_one_ruled_panel_with_hairline_rows():
    from app.style import CSS
    assert ".st-key-bvb-table { border: 1px solid var(--bvb-rule);" in CSS
    row = CSS[CSS.index(".bvb-row {"):]
    row = row[:row.index("}")]
    assert "border-bottom: 1px solid var(--bvb-line)" in row and "background: transparent" in row

def test_numbers_are_mono_with_tabular_figures():
    from app.style import CSS
    value = CSS[CSS.index('[data-testid="stMetricValue"]'):]
    value = value[:value.index("}")]
    assert "IBM Plex Mono" in value and "tabular-nums" in value
```

- [ ] **Step 2: Run them to see them fail** → FAIL.
- [ ] **Step 3: Restyle:** tiles are `st.metric`, so give `[data-testid="stMetricValue"]` a rule of its own (out of the headline rule); topic name `.bvb-topic` in `DISPLAY` wide (`"wdth" 122`), weight 800; tiles' values mono ~2.5rem weight 500 in their side's text color, names as `.bvb-label`; overview title `DISPLAY`; table: one ruled panel, rows transparent with `line` hairlines, hover background `--bvb-card`; category tiles ruled, "Browse all" dashed; button groups square with the selected one `ink`-filled; Our data: fonts only, keep its section lines. Keep the 480px phone rules for rows.
- [ ] **Step 4: Run `pytest`** → all pass.
- [ ] **Step 5: Commit** `git commit -am "Restyle the topic page, Categories, and Our data"`

### Task 7: Look check in both modes, then the docs

**Files:**
- Modify: `CLAUDE.md` (Current status), `docs/BUILD_PLAN.md` (tick "Redesign step 1")

- [ ] **Step 1: Run the app locally** (`source .venv/bin/activate && streamlit run app/streamlit_app.py`) and screenshot, in Light and in Dark (Streamlit's Settings menu), at desktop width and at 375px: Home; Categories; one category table; the all-topics table; `/topic?q=kubernetes&range=5y`; `/topic?q=rust&range=10y` (many crossings); a building-only topic from the Categories "Quiet" rows; Our data; the edit-terms pop-up and the Suggest terms panel. Compare with the mockup's tab F.
- [ ] **Step 2: Check the Review Focus list** against the screenshots: dark menu on a light device; 375px wrapping; shading at every crossing in `rust`; no shading on the building-only topic; "Humanoid robots" and "Retrieval-augmented generation" wrap in the header and table.
- [ ] **Step 3: Search for old tells:** `grep -rn "Fraunces\|Inter-Variable\|✦\|border-radius: 1[0-9]px\|#FFFFF9\|#1A1917\|Hype is noise" app tests` → no matches.
- [ ] **Step 4: Run `pytest`** → all pass; paste the summary line.
- [ ] **Step 5: Update docs:** CLAUDE.md "Current status" gets a Dec 17 line ("the instrument look: Archivo and IBM Plex Mono, graph-paper page, square ruled panels, tagline 'Is anyone actually building it?', lead shading on the main chart; light and dark"); tick the BUILD_PLAN item.
- [ ] **Step 6: Commit** `git commit -am "Note the instrument look"` and report to the owner with the screenshots. Deploying and pushing wait for the owner's go-ahead.
