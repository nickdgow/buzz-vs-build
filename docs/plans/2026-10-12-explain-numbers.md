# Explain the Numbers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every tile shows its "from what" (start → end shares, and the typical topic for talk vs. building). A collapsed "How this works" panel explains the method. The verdict stops ranking a topic against itself and states the true comparison count.

**Architecture:**
- `core/verdict.py` gains `typical_ratio`, leaves out the topic's own term everywhere, and renames `Verdict.market_terms` to `compared`.
- `app/view.py` gains `format_share`, `talk_vs_building`, `CHART_CAPTION`, and `about_text`. `tiles()` takes the typical value.
- The page wires them in. `core/search.py` is unchanged.

**Tech Stack:** Python 3.12, Streamlit 1.65, pytest 9, standard-library `math` and `statistics`.

**Spec:** `docs/specs/2026-10-12-explain-numbers-design.md`

## Global Constraints

- Wording is exactly as in the spec and the code below. Use the "×" sign, the "→" arrow, and an en dash "–" between months.
- A term is the topic's own when `parse_query(term) == result.query`. It's left out of the market, `typical_ratio`, and the ranks.
- `typical_ratio` uses the same usability rule (`_term_ratio`) and toggle mode as the verdict. It returns `None` with no reference or with fewer than `MIN_MARKET_TERMS` usable terms.
- No new packages. Tests never read `data/`. Run `python -m pytest -q` before every commit touching `core/`.
- Commit messages are short and imperative and end with the `Co-Authored-By` trailer.

## Review Focus

1. **A ratio of exactly 0** (talk vanished by the end) must not divide by zero in the caption. Task 2 (`test_talk_vs_building_when_talk_stopped`).
2. **A share just under a band edge** (0.996%, 9.96%) must round into the next band ("1.0%", "10%"), not show three digits. Task 2 (`test_format_share`).
3. **Searching a market term exactly** ("linux") must leave it out of the market, the typical value, and the ranks. Task 1 (`test_own_term_is_left_out_of_market_and_ranks`, `test_typical_ratio_leaves_out_own_term`).
4. **The typical value follows the toggle.** Task 1 (`test_typical_ratio_follows_toggle`).
5. **The panel shows before any search**, and nothing in it is user text. Task 2 (`test_how_this_works_shows_before_a_search`).

---

### Task 1: Verdict fixes and the typical value

**Files:** Modify `core/verdict.py`, `app/view.py` (field rename only); Test `tests/test_verdict.py`, `tests/test_view.py`.

**Interfaces:**
- Produces:
  - `typical_ratio(result: SearchResult, reference: Reference | None) -> float | None`
  - `Verdict.compared: int = 0`, which replaces `market_terms`
  - `_other_terms(result, reference) -> dict[str, dict[date, RefMonth]]`

- [ ] **Step 1: Write the failing tests**

In `tests/test_verdict.py`:
- Import `typical_ratio`.
- In `test_talk_ahead_at_exactly_nine_in_ten`, change `assert v.market_terms == 20` to `assert v.compared == 20`.
- Append:

```python
def test_own_term_is_left_out_of_market_and_ranks():
    # topic() searches "topic"; a market term with that exact query must not count.
    terms = {**reference().terms, "topic": ref_term(1000)}
    v = verdict(topic(19), Reference(terms))
    assert v.compared == 20
    assert v.effect == pytest.approx(19 / 10.5)           # market median without "topic"
    assert (v.kind, v.talk_rank) == ("talk_ahead", pytest.approx(0.9))


def test_typical_ratio_is_the_market_median_for_the_range():
    assert typical_ratio(topic(19), reference()) == pytest.approx(10.5)


def test_typical_ratio_leaves_out_own_term():
    terms = {**reference().terms, "topic": ref_term(1000)}
    assert typical_ratio(topic(19), Reference(terms)) == pytest.approx(10.5)


def test_typical_ratio_needs_a_reference_and_20_terms():
    assert typical_ratio(topic(19), None) is None
    assert typical_ratio(topic(19), reference(ks=range(1, 20))) is None   # 19 terms


def test_typical_ratio_follows_toggle():
    ref = reference(gh_all_end=2.0)
    assert typical_ratio(topic(19, include_automated=True), ref) == pytest.approx(5.25)
    assert typical_ratio(topic(19), ref) == pytest.approx(10.5)
```

In `tests/test_view.py`, replace `market_terms=87` with `compared=87` in both verdict-block tests.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m pytest tests/test_verdict.py tests/test_view.py -q`
Expected: an `ImportError` for `typical_ratio`. After that's fixed, `TypeError: unexpected keyword argument 'compared'` for the view tests.

- [ ] **Step 3: Implement**

In `core/verdict.py`:
- Add `from core.query import parse_query`.
- In `Verdict`, replace `market_terms: int = 0` with `compared: int = 0   # typical topics the effect was ranked against`.
- Add, after `evidence_reasons`:

```python
def _other_terms(result: SearchResult, reference: Reference) -> dict[str, dict[date, RefMonth]]:
    """Reference terms except the topic's own (a market term searched exactly)."""
    return {term: series for term, series in reference.terms.items()
            if parse_query(term) != result.query}


def typical_ratio(result: SearchResult, reference: Reference | None) -> float | None:
    """The market's talk-vs-building ratio for the result's own start and end.

    None without a reference or with fewer than MIN_MARKET_TERMS usable terms.
    """
    if reference is None:
        return None
    ratios = [ratio for series in _other_terms(result, reference).values()
              if (ratio := _term_ratio(series, result.start, result.end,
                                       result.include_automated)) is not None]
    return median(ratios) if len(ratios) >= MIN_MARKET_TERMS else None
```

- In `verdict()`:
  - Delete the `market_terms = len(reference.terms)` line.
  - Drop `market_terms=market_terms` from the not-enough-evidence and not-enough-history returns.
  - Loop over `_other_terms(result, reference).items()` instead of `reference.terms.items()`.
  - In the final return, replace `market_terms=market_terms` with `compared=len(effects)`.

In `app/view.py`'s `verdict_block`, change `CAVEAT.format(terms=v.market_terms)` to `CAVEAT.format(terms=v.compared)`.

- [ ] **Step 4: Run to verify they pass**

Run: `python -m pytest tests/test_verdict.py tests/test_view.py -q`, then `python -m pytest -q`.
Expected: all pass, 203 in total.

- [ ] **Step 5: Commit** with the message "Leave a topic's own term out of the market and count what it's ranked against".

---

### Task 2: Tiles, chart caption, and the "How this works" panel

**Files:** Modify `app/view.py`, `app/streamlit_app.py`; Test `tests/test_view.py`, `tests/test_app.py`.

**Interfaces:**
- Consumes: `core.verdict.typical_ratio`; `pipeline.build_reference.REFERENCE_TERMS`.
- Produces:
  - `format_share(share: float) -> str`
  - `talk_vs_building(ratio: float | None, typical: float | None) -> str`
  - `tiles(result, typical: float | None = None)`
  - `CHART_CAPTION: str`
  - `about_text(market_terms: int) -> str`

- [ ] **Step 1: Write the failing tests**

In `tests/test_view.py`:
- Import `CHART_CAPTION`, `about_text`, `format_share`, and `talk_vs_building` (keep the import list alphabetical; constants first).
- Replace `test_tiles` with the version below and append the rest:

```python
def test_tiles():
    hn, gh, talk = tiles(BASE, typical=1.49)
    assert (hn.label, hn.value) == ("Hacker News growth", "+50%")
    assert hn.caption == ("Share of all HN stories: 10% → 10% "
                          "(3-month average, Jan 2020 – Jun 2020)")
    assert gh.caption.startswith("Share of all GitHub pushes: 10% → 10%")
    assert (talk.label, talk.value) == ("Talk vs. building", "1.25×")
    assert talk.caption == "Talk grew 1.25× as fast as building · Typical topic: 1.49×"


@pytest.mark.parametrize("share, shown", [
    (0.0, "0%"), (0.154, "15%"), (0.0996, "10%"), (0.0105, "1.1%"), (0.00996, "1.0%"),
    (0.0051, "0.51%"), (0.00087, "0.087%"), (0.0000405, "0.0041%")])
def test_format_share(share, shown):
    assert format_share(share) == shown


def test_talk_vs_building_both_directions():
    assert talk_vs_building(2.379, None) == "Talk grew 2.38× as fast as building"
    assert talk_vs_building(0.6, 1.49) == ("Building grew 1.67× as fast as talk · "
                                           "Typical topic: 1.49×")


def test_talk_vs_building_when_talk_stopped():
    assert talk_vs_building(0.0, None) == "Talk has stopped while building continues"


def test_talk_vs_building_without_a_ratio():
    assert talk_vs_building(None, 1.49) == "Needs talk and building at the start of the range."


def test_about_text_has_every_section_and_the_market_size():
    text = about_text(87)
    for lead in ("**The question.**", "**What a match means.**", "**Why shares, not counts.**",
                 "**Talk vs. building.**", "**The verdict.**", "**What's left out.**",
                 "**Blind spots.**", "**Sources.**"):
        assert lead in text
    assert "up to 87 everyday tech topics" in text


def test_chart_caption():
    assert CHART_CAPTION == ("Both lines start at 100. A line at 150 means that share is "
                             "50% higher than at the start.")
```

(`BASE` rows have `hn_avg = gh_avg = 0.1`, so both shares read "10%".)

In `tests/test_app.py`:
- In `test_search_shows_tiles_chart_and_lists`, change `"Signal-to-code"` to `"Talk vs. building"`, and add after the `plotly_chart` assert:
  `assert any(c.value.startswith("Both lines start at 100.") for c in at.caption)`
- Append:

```python
def test_how_this_works_shows_before_a_search(sample_app):
    at = sample_app.run()
    assert not at.exception
    assert [e.label for e in at.expander] == ["How this works"]
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m pytest tests/test_view.py tests/test_app.py -q`
Expected: an `ImportError` (`format_share`) in `test_view.py`. In `tests/test_app.py`, the tiles test fails on the label, and the expander test fails.

- [ ] **Step 3: Implement**

In `app/view.py`, add `import math`. Replace `tiles` with the version below, and add the other functions after `month_label`:

```python
def format_share(share: float) -> str:
    """A share as a percent: '15%', '1.5%', '0.51%', '0.0041%'; '0%' for zero.

    Two significant digits below 1%, one decimal below 10%, whole numbers above.
    Rounds first, so 0.996% reads '1.0%' and 9.96% reads '10%'.
    """
    percent = float(f"{share * 100:.2g}")
    if percent == 0:
        return "0%"
    if percent >= 10:
        return f"{percent:.0f}%"
    if percent >= 1:
        return f"{percent:.1f}%"
    return f"{percent:.{1 - math.floor(math.log10(percent))}f}%"


def talk_vs_building(ratio: float | None, typical: float | None) -> str:
    """The talk-vs-building caption, in whichever direction reads naturally."""
    if ratio is None:
        return "Needs talk and building at the start of the range."
    if ratio == 0:
        text = "Talk has stopped while building continues"
    elif ratio >= 1:
        text = f"Talk grew {ratio:.2f}× as fast as building"
    else:
        text = f"Building grew {1 / ratio:.2f}× as fast as talk"
    return text if typical is None else f"{text} · Typical topic: {typical:.2f}×"


def tiles(result: SearchResult, typical: float | None = None) -> tuple[Tile, Tile, Tile]:
    """The three headline tiles, each captioned with what its number is made of."""
    first, last = result.months[0], result.months[-1]
    span = f"3-month average, {month_label(result.start)} – {month_label(result.end)}"
    return (
        Tile("Hacker News growth", format_growth(result.hn_growth),
             f"Share of all HN stories: {format_share(first.hn_avg)} → "
             f"{format_share(last.hn_avg)} ({span})"),
        Tile("GitHub growth", format_growth(result.gh_growth),
             f"Share of all GitHub pushes: {format_share(first.gh_avg)} → "
             f"{format_share(last.gh_avg)} ({span})"),
        Tile("Talk vs. building", format_ratio(result.signal_to_code_now),
             talk_vs_building(result.signal_to_code_now, typical)),
    )


CHART_CAPTION = ("Both lines start at 100. A line at 150 means that share is 50% higher "
                 "than at the start.")


def about_text(market_terms: int) -> str:
    """The "How this works" panel, as Markdown (no user text inside)."""
    return f"""\
**The question.** Is the buzz backed by building? *Talk* is Hacker News stories whose
titles match your search. *Building* is pushes to GitHub repos whose names match
(owner/project).

**What a match means.** Whole words, in HN titles and GitHub repo names only (not
code or descriptions). Commas mean OR; a leading minus leaves a word out; spaces,
hyphens, and underscores count as the same.

**Why shares, not counts.** Both sites grew a lot, so raw counts mostly show that
growth. A share is the topic's stories (or pushes) divided by all stories (or pushes)
that month, averaged over 3 months. Growth is how much that share changed from the
first month to the last.

**Talk vs. building.** (1 + talk growth) ÷ (1 + building growth). The typical topic
sits near 1.5, not 1, because GitHub keeps filling with repos whose names mention no
technology. Compare with the typical topic, not with 1.

**The verdict.** Your topic is compared with up to {market_terms} everyday tech topics,
from every start month that leaves at least 3 years to the end. It's shown only when
your topic is more extreme than 9 in 10 of them.

**What's left out.** Bot accounts, and automated repos (scripts that push thousands of
times a month) unless you switch them on.

**Blind spots.** Hacker News leans toward software and startups. Much industrial work
happens off GitHub. Mature tools rarely appear in new repo names. Projects named
without your term are missed. Data covers Jan 2015 – May 2026.

**Sources.** Hacker News (Algolia API) and GH Archive (via Google BigQuery).
"""
```

Delete the old `tiles` function.

In `app/streamlit_app.py`:
- Import `typical_ratio` alongside `verdict`, and add `from pipeline.build_reference import REFERENCE_TERMS`.
- In `main`, right after the `select_slider` call:

```python
    with st.expander("How this works"):
        st.markdown(view.about_text(len(REFERENCE_TERMS)))
```

- `show_result(result, v)` becomes `show_result(result, v, typical: float | None)`:
  - Use `view.tiles(result, typical)`.
  - Add `st.caption(view.CHART_CAPTION)` right after `st.plotly_chart(fig)`, inside the `if chart is not None:` block.
- The last line of `main` becomes `show_result(result, verdict(result, reference), typical_ratio(result, reference))`.

- [ ] **Step 4: Run to verify they pass**

Run: `python -m pytest tests/test_view.py tests/test_app.py -q`, then `python -m pytest -q`.
Expected: all pass, 217 in total.

- [ ] **Step 5: Commit** with the message "Explain each tile and add a How this works panel".

---

### Task 3: Check on real data and record

**Files:** Modify `docs/BUILD_PLAN.md`, `CLAUDE.md`. Scratch: `<scratchpad>/verdicts.py` (exists), `<scratchpad>/tiles.py`.

- [ ] **Step 1:** Rerun `PYTHONPATH="$PWD" python <scratchpad>/verdicts.py`.
  Expected:
  - Linux `talk_ahead` at about 96%, and Blockchain `building_ahead`.
  - The rest unchanged from Oct 12 (typical or held back).
- [ ] **Step 2:** Write `<scratchpad>/tiles.py`. It prints `view.tiles(result, typical_ratio(result, ref))` for rust, kubernetes, and the Simulation taxonomy over Jan 2020 – May 2026.
  Run it with `PYTHONPATH="$PWD"`.
  Expected:
  - Rust: "0.51% → 1.0%" (HN) and "Talk grew 2.38× as fast as building · Typical topic: 1.49×".
  - Kubernetes: "Building grew 1.67× as fast as talk".
  - Simulation: shares like "0.0041% → 0.018%".
- [ ] **Step 3:** Update the docs.
  - In `docs/BUILD_PLAN.md`, tick these two Week 3 items, appending "(done Oct 12)" to each:
    - "Explain 'change in share'…"
    - "Short About panel…"
  - In `CLAUDE.md` Current status, replace "Next: explain the numbers, then the" with "Oct 12: tiles explain their numbers, plus a How this works panel. Next: the".
- [ ] **Step 4:**
  - Commit with the message "Update plan and status after explaining the numbers".
  - Restart the app on localhost, and tell the user to open "How this works" and to try `rust` and `kubernetes`.
