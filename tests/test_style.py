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


def test_both_modes_use_the_approved_colors():
    # Dec 17 instrument look: cool graph paper, not cream or warm charcoal. Light cards stay
    # white: the amber line is only 2.95:1 on the mockup's #F8F9F8.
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
    assert ('html[data-bvb-scheme="dark"] :is([data-testid="stPopoverBody"], [data-testid="stDialog"]) '
            '{ color-scheme: dark; }') in CSS     # Dec 17: the time-range dialog too
    assert ('html[data-bvb-scheme="light"] :is([data-testid="stPopoverBody"], [data-testid="stDialog"]) '
            '{ color-scheme: light; }') in CSS     # Dec 17: the time-range dialog too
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


def test_result_rows_share_one_bottom_edge():
    # Direction A (Dec 18): the tile row, the chart beside its side column, and the secondary
    # charts each stretch to one height on wide screens.
    from app.style import CSS
    wide = CSS[CSS.index("Direction A (Dec 18): the rows are"):]
    wide = wide[wide.index("@media (min-width: 641px) {"):]
    wide = wide[:wide.index("\n}")]
    for row in (".st-key-bvb-tiles", ".st-key-bvb-toprow", ".st-key-bvb-secondary"):
        assert row in wide
    assert "align-items: stretch" in wide


def test_report_only_styles_are_gone():
    # Direction A draws no rail, exhibit labels, takeaways box, callouts or standfirst.
    from app.style import CSS
    for gone in ("bvb-rail", "bvb-exl", "bvb-tk", ".bvb-no {", "bvb-stand", "bvb-exrow",
                 "g.annotation rect.bg", "bvb-frow", "@media (max-width: 899px)"):
        assert gone not in CSS, gone


def test_side_column_overview_and_stories():
    from app.style import CSS
    assert ".bvb-src {" in CSS                                  # the muted source lines
    # The Overview's text is capped at about 8 lines until More is ticked.
    assert "-webkit-line-clamp: 8" in CSS and ".bvb-ov-toggle:checked ~ .bvb-ov-text" in CSS
    meta = _rule(CSS, ".bvb-sty-meta")
    assert "IBM Plex Mono" in meta and "tabular-nums" in meta


def test_repos_that_stuck_tile_has_its_legend_columns_and_hover():
    from app.style import CSS
    assert ".bvb-stuck-legend {" in CSS               # Exhibit 02's legend, under its title
    legend = CSS[CSS.index(".bvb-stuck-legend {"):]
    assert "flex-direction: column" not in legend[:legend.index("}")]   # one row (Dec 19)
    for rule in (".bvb-stuck-bar", ".bvb-stuck-typ", ".bvb-stuck-year", ".bvb-stuck-early-label"):
        assert rule in CSS
    # Hover on a computer, tap (focus) on a phone.
    assert ".bvb-stuck-col:is(:hover, :focus) .bvb-stuck-chip" in CSS
    # Dec 19: the other years' bars dim while one is hovered.
    assert ".bvb-stuck:has(.bvb-stuck-col:is(:hover, :focus))" in CSS


# Noise and signal backdrop (docs/specs/2026-12-11-noise-signal-backdrop-design.md).
def test_backdrop_script_draws_in_the_site_colors_for_both_modes():
    from app.style import BACKDROP
    assert BACKDROP.startswith('<script id="bvb-backdrop-script">') and BACKDROP.endswith("</script>")
    for color in (LIGHT["talk"], LIGHT["build"], DARK["talk"], DARK["build"]):
        assert color in BACKDROP
    assert "__PALETTE__" not in BACKDROP                     # the palette was filled in
    assert "bvbScheme" in BACKDROP                           # follows the Light/Dark mark


def test_backdrop_runs_once_and_respects_visitors():
    from app.style import BACKDROP
    assert "window.bvbBackdrop" in BACKDROP                  # Streamlit re-sends it every rerun
    assert "prefers-reduced-motion" in BACKDROP              # a still frame for less motion
    assert "900" in BACKDROP                                 # hidden on phones
    assert "location.pathname" in BACKDROP                   # full strength only on Home


def test_backdrop_sits_behind_the_page_and_takes_no_space():
    from app.style import CSS
    assert "#bvb-backdrop {" in CSS and "pointer-events: none" in CSS
    assert ".stElementContainer:has(#bvb-backdrop-script) { display: none; }" in CSS
    assert '[data-testid="stAppViewContainer"] { position: relative; z-index: 1; }' in CSS


# Instrument look (docs/specs/2026-12-17-instrument-look-design.md).
def test_fonts_are_archivo_and_plex_mono():
    import re
    from pathlib import Path
    from app.style import CSS, PLOT_FONT
    fonts = Path(__file__).resolve().parents[1] / "app" / "static" / "fonts"
    for name in ("Archivo-Variable.ttf", "IBMPlexMono-Regular.ttf", "IBMPlexMono-Medium.ttf",
                 "IBMPlexMono-SemiBold.ttf", "OFL-Archivo.txt", "OFL-IBMPlexMono.txt"):
        assert (fonts / name).exists()
    assert 'url("/app/static/fonts/Archivo-Variable.ttf")' in CSS
    assert 'url("/app/static/fonts/IBMPlexMono-Medium.ttf")' in CSS
    assert "Fraunces" not in CSS and not re.search(r"\bInter\b", CSS)
    assert not list(fonts.glob("Fraunces*")) and not list(fonts.glob("Inter*"))
    assert PLOT_FONT.startswith('"IBM Plex Mono"')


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


def test_logo_is_two_squares_and_the_wordmark():
    from pathlib import Path
    svg = Path(__file__).resolve().parents[1].joinpath("app", "static", "logo.svg").read_text()
    assert svg.count("<rect") == 2 and "<circle" not in svg
    assert 'aria-label="Buzz vs. Build"' in svg and "Archivo" in svg
    # Review fix: an SVG shown as an image can't load web fonts, so the wordmark is
    # Archivo's own letter shapes, not text that falls back to Helvetica.
    assert "<text" not in svg and svg.count('class="word"') == 1 and "<path" in svg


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


def test_table_header_keeps_the_label_font():
    # The rows' mono numbers rule must not reach the header's Stories cell.
    from app.style import CSS
    assert ".bvb-row-head .bvb-row-stories { font: inherit; }" in CSS


def test_growth_numbers_are_colored_by_side():
    from app.style import CSS
    assert '.st-key-bvbcard-talk [data-testid="stMetricValue"] { color: var(--bvb-talk-text); }' in CSS
    assert '.st-key-bvbcard-build [data-testid="stMetricValue"] { color: var(--bvb-build-text); }' in CSS
    assert "bvbcard-tile-0" not in CSS and "bvbcard-tile-1 " not in CSS


# Review minors (Dec 17).
def _rule(css: str, selector: str) -> str:
    """The declarations of the first rule that starts with this selector."""
    start = css.index(selector + " {")
    return css[start:css.index("}", start)]


def test_popover_buttons_match_the_other_buttons():
    from app.style import CSS
    assert '[data-testid="stPopoverButton"] :is(p, span:not([data-testid="stIconMaterial"]))' in CSS
    chip = _rule(CSS, '.stApp [data-testid="stPopoverButton"]')
    assert "var(--bvb-rule)" in chip and "transparent" in chip


def test_small_readouts_are_mono():
    from app.style import CSS
    for selector in (".st-key-bvb-crumbs [data-testid=\"stPageLink\"] p", ".bvb-stuck-legend",
                     ".bvb-stuck-year", ".st-key-bvb-units [data-testid=\"stCaptionContainer\"] p",
                     ".st-key-bvb-range [data-testid=\"stSelectbox\"] *"):
        assert "IBM Plex Mono" in _rule(CSS, selector), selector


def test_long_topic_names_wrap_and_tile_numbers_shrink():
    from app.style import CSS
    assert "overflow-wrap: anywhere" in _rule(CSS, ".bvb-topic")
    assert "clamp(1.8rem, 3vw, 2.5rem)" in _rule(CSS, '.stApp [data-testid="stMetricValue"]')


def test_time_range_dialog_gets_the_square_look():
    from app.style import CSS
    box = _rule(CSS, '[data-testid="stDialog"] [role="dialog"]')
    assert "border-radius: 0" in box and "var(--bvb-page)" in box and "var(--bvb-rule)" in box
    assert ':is(.stApp, [data-testid="stPopoverBody"], [data-testid="stDialog"])' in CSS


def test_table_last_row_has_no_double_edge():
    from app.style import CSS
    assert ".st-key-bvb-table > :last-child .bvb-row { border-bottom: none; }" in CSS


def test_dialog_text_rule_leaves_button_labels_alone():
    # The Apply button's label must keep the page color on its ink fill (found in the look check).
    from app.style import CSS
    text = _rule(CSS, '[data-testid="stDialog"] [role="dialog"] :is(h1, h2, h3, h4, label)')
    assert "var(--bvb-ink)" in text
    assert '[role="dialog"] :is(h1, h2, h3, h4, p, span, label, div)' not in CSS
    label = _rule(CSS, '[data-testid="stDialog"] [role="dialog"] [data-testid="stBaseButton-primary"] '
                       '[data-testid="stMarkdownContainer"] p')
    assert "var(--bvb-page)" in label


def test_home_findings_strip_is_ruled_with_a_mono_header_and_clickable_cells():
    from app.style import CSS
    panel = CSS[CSS.index(".st-key-bvb-findings {"):]
    assert "border: 1px solid var(--bvb-ink)" in panel[:panel.index("}")]
    head = CSS[CSS.index(".bvb-fhead {"):]
    head = head[:head.index("}")]
    assert "IBM Plex Mono" in head and "uppercase" in head and "11px" in head
    assert '[class*="st-key-bvbtap-find"]:hover .bvb-fcell' in CSS
    vals = CSS[CSS.index(".bvb-fcell-vals {"):]
    assert "tabular-nums" in vals[:vals.index("}")]
    # Cells sit side by side, split by hairlines; on phones they stack with hairlines across.
    assert '.st-key-bvb-findings [data-testid="stColumn"] + [data-testid="stColumn"]' in CSS
    phone = CSS[CSS.index("/* Phones: the cells stack"):]
    assert "border-top: 1px solid var(--bvb-line)" in phone[:phone.index("\n}")]


def test_tile_row_readouts_shrink_and_wrap_never_clip():
    # Final review: four tiles beside the rail clipped "Too ear…" and "246 → 4…".
    from app.style import CSS
    assert ('.st-key-bvb-tiles [data-testid="stMetricValue"] { font-size: '
            "clamp(1.35rem, 1.9vw, 1.85rem); }") in CSS
    wrap = CSS[CSS.index('.st-key-bvb-tiles :is([data-testid="stMetricValue"]'):]
    rule = wrap[:wrap.index("}")]
    assert "white-space: normal" in rule and "text-overflow: clip" in rule
    assert "overflow-wrap: anywhere" not in rule      # "246 → 412" breaks at a space only
    # Direction A has no rail, so the four tiles stay in one row down to 900px (Dec 18).
    assert "(max-width: 1279px)" not in CSS
    middle = CSS[CSS.index("@media (min-width: 641px) and (max-width: 899px)"):]
    middle = middle[:middle.index("\n}")]
    assert ".st-key-bvb-tiles" in middle and "flex-wrap: wrap" in middle
    assert "calc(50% - 1rem)" in middle                # two across only on narrow tablets


def test_tile_flags_are_quiet_neutral_tags_not_the_talk_color():
    # Direction A (Dec 18): "Thin data" was an orange badge in the label, the talk color.
    from app.style import CSS
    rule = CSS[CSS.index(".bvb-flag {"):]
    rule = rule[:rule.index("}")]
    assert "var(--bvb-muted)" in rule and "border: 1px solid" in rule
    assert "--bvb-talk" not in rule and "orange" not in rule


def test_secondary_cards_share_one_body_height_and_pin_their_source():
    # Direction A (Dec 18): the three secondary cards fill alike, like mockup A.
    from app.style import CSS
    assert ".bvb-stuck-plot { position: relative; height: 190px;" in CSS
    pin = CSS[CSS.index(".st-key-bvb-secondary [class*=\"st-key-bvbcard\"] > [data-testid=\"stElementContainer\"]:last-child"):]
    assert "margin-top: auto" in pin[:pin.index("}")]


def test_findings_strip_header_centers_and_values_stack():
    # Owner, Dec 18: the header label sat lower than its link, and "Build +224%" wrapped
    # under "Talk" in one cell only.
    from app.style import CSS
    head = CSS[CSS.index(".st-key-bvb-findings .st-key-bvb-findhead {"):]
    assert "align-items: center" in head[:head.index("}")]
    vals = CSS[CSS.index(".bvb-fcell-vals {"):]
    assert "flex-direction: column" in vals[:vals.index("}")]


def test_hero_tagline_fits_one_line_on_desktop():
    # Owner, Dec 18: "Is anyone building it?" (about 11.6em wide) on one line in the 45rem column.
    from app.style import CSS
    assert "font-size: clamp(2.6rem, 5.2vw, 3.8rem)" in CSS
    assert 11.6 * 3.8 < 45


def test_hero_legend_keys_are_the_logos_squares():
    # Owner, Dec 18: square keys in the logo's own colors, not dashes.
    from app.style import CSS, LIGHT
    key = CSS[CSS.index(".bvb-ch::before {"):]
    key = key[:key.index("}")]
    assert "width: 10px; height: 10px;" in key
    assert f".bvb-ch-talk::before {{ background: {LIGHT['talk']}; }}" in CSS
    assert f".bvb-ch-build::before {{ background: {LIGHT['build']}; }}" in CSS


def test_chart_hover_script_draws_tags_from_plotly_events():
    """Dec 19: the on-line tags script is inlined once, reads Plotly's hover events, and puts
    tag text in with textContent (it's data), never as HTML."""
    from app.style import CHART_HOVER, CSS
    assert CHART_HOVER.startswith('<script id="bvb-chart-hover">') and CHART_HOVER.endswith("</script>")
    for needed in ("plotly_hover", "plotly_unhover", "customdata", "textContent", "bvbChartHover"):
        assert needed in CHART_HOVER
    assert "innerHTML" not in CHART_HOVER
    assert "${when} · ${m.text}" in CHART_HOVER                   # each tag leads with the month
    for cls in (".bvb-hover-tag", ".bvb-hover-dot", ".bvb-hover-gap"):
        assert cls in CSS


def test_search_status_replaces_streamlit_spinners():
    """Dec 19: every wait uses the ruled-bar status; no Streamlit spinner is left."""
    from pathlib import Path
    from app.style import CSS
    app_code = Path("app/streamlit_app.py").read_text()
    assert "st.spinner(" not in app_code and 'show_spinner="' not in app_code
    for rule in (".bvb-status {", ".bvb-status-track i {", "prefers-reduced-motion"):
        assert rule in CSS


def test_stylesheet_has_no_tag_like_text():
    """Dec 19: a "<" before a letter inside the CSS (like "<integer>") makes Streamlit's HTML
    filter drop the whole stylesheet, so the site loses its look."""
    import re
    from app.style import CSS
    body = CSS.removeprefix("<style>").removesuffix("</style>")
    assert not re.findall(r"<[a-zA-Z/!]", body)


def test_logo_squares_are_the_same_size_side_by_side():
    # Dec 20: the purple square used to overlap the orange one, so orange looked smaller.
    import re
    from pathlib import Path
    svg = Path(__file__).resolve().parents[1].joinpath("app", "static", "logo.svg").read_text()
    (x1, y1, w1, h1), (x2, y2, w2, h2) = [tuple(float(v) for v in m) for m in re.findall(
        r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)]
    assert w1 == h1 == w2 == h2 and y1 == y2          # two equal squares on one line
    assert x2 >= x1 + w1                              # side by side, no overlap
