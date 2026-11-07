"""Display-ready values for the Streamlit app.

Spec: docs/specs/2026-10-07-streamlit-prototype-design.md. No Streamlit calls
here, so every rule is testable without a browser.
"""

from __future__ import annotations

import base64
import csv
import html
import io
import math
import re
from urllib.parse import quote
from dataclasses import dataclass
from datetime import date

import pandas as pd

from core.metrics import add_months
from core.search import (CONCENTRATION, MIN_MONTHS, MIN_REPOS, MIN_STORIES, RepoMatch,
                         SearchResult, StoryMatch)
from core.verdict import Verdict, evidence_reasons

DASH = "—"
NO_MATCHES = "No matches."
HN, GH = "Hacker News", "GitHub"
# One-click searches for first-time visitors, each with its time range (chosen
# Oct 13; ranges Nov 4). Blockchain gives a verdict (building ahead), Python a
# typical result. LLM uses 3 years: it barely existed before 2023, so over 5 years
# it grew from almost nothing (+5,000,000% on GitHub) and showed only a guardrail.
TRY_CHIPS = (("Blockchain", "blockchain", "Past 5 years"),
             ("Python", "python", "Past 5 years"),
             ("LLM", "llm, large language model", "Past 3 years"))
# Time-range presets (Nov 4), counted back from the last month of data; None = all
# of it. Under 3 years there's no verdict (core.verdict), so those say "chart only".
RANGE_PRESETS = {"Past year (chart only)": 12, "Past 2 years (chart only)": 24,
                 "Past 3 years": 36, "Past 5 years": 60, "Past 10 years": 120,
                 "All (since 2015)": None}
CUSTOM = "Custom…"
DEFAULT_PRESET = "Past 5 years"
# Characters Streamlit's Markdown treats as formatting; `$` starts LaTeX math.
_MARKDOWN = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$])")


@dataclass(frozen=True)
class Tile:
    """One headline tile: a label, its value as shown, a caption, and any flags beside the label."""

    label: str
    value: str
    caption: str
    flags: tuple[str, ...] = ()


def escape_markdown(text: str) -> str:
    """Text with Markdown and LaTeX characters backslash-escaped, so it shows as typed."""
    return _MARKDOWN.sub(r"\\\1", text)


def format_growth(growth: float | None) -> str:
    """A growth fraction as a signed whole percent (0.42 → '+42%'); '—' if None."""
    if growth is None:
        return DASH
    percent = round(growth * 100)
    if percent == 0:
        return "0%"
    return f"{'+' if percent > 0 else '−'}{abs(percent):,}%"


def format_ratio(ratio: float | None) -> str:
    """Signal-to-code as '1.15×'; '—' if None."""
    return DASH if ratio is None else f"{ratio:.2f}×"


def month_label(month: date) -> str:
    """A month as 'Jan 2020'."""
    return month.strftime("%b %Y")


def format_momentum(value: float | None) -> str:
    """A 12-month change as '+50%' or '−42%' (true minus); '> +999%' when huge; 'New' when None."""
    if value is None:
        return "New"
    if value > 9.99:
        return "> +999%"
    return f"{value:+.0%}".replace("-", "−")


SPARK_TALK, SPARK_BUILD = "#EB6834", "#2A78D6"


def _points(values: tuple[float, ...], width: int, height: int) -> str:
    """SVG polyline points for values scaled to their own peak, 4 px from top and bottom."""
    peak = max(values) or 1.0
    step = width / (len(values) - 1)
    return " ".join(f"{round(i * step, 1):g},{round(height - 4 - v / peak * (height - 8), 1):g}"
                    for i, v in enumerate(values))


def sparkline_svg(talk: tuple[float, ...], build: tuple[float, ...], width: int,
                  height: int) -> str:
    """Two lines (talk orange, building blue), each scaled to its own peak, as SVG markup.

    Fixed colors: inside an <img> the SVG can't read the page's CSS variables. Both
    read well on the light and dark backgrounds.
    """
    lines = "".join(
        f'<polyline fill="none" stroke="{color}" stroke-width="2.5" '
        f'stroke-linejoin="round" stroke-linecap="round" points="{_points(values, width, height)}"/>'
        for color, values in ((SPARK_TALK, talk), (SPARK_BUILD, build)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" preserveAspectRatio="none">{lines}</svg>')


def sparkline_img(talk: tuple[float, ...], build: tuple[float, ...], width: int, height: int,
                  label: str) -> str:
    """The sparkline as an <img> (st.html strips inline <svg>); label is our own topic name."""
    encoded = base64.b64encode(sparkline_svg(talk, build, width, height).encode()).decode()
    return (f'<img class="bvb-spark" src="data:image/svg+xml;base64,{encoded}" '
            f'alt="{html.escape(label)}: talk and building over two years">')


def story_sentence(talk: float, build: float) -> str:
    """One plain sentence for a featured topic's 12-month talk and building changes."""
    if talk < 0 < build:
        return "The talk cooled while developers kept building."
    if build < 0 < talk:
        return "The buzz grew while building slowed."
    if talk < 0 and build < 0:
        return "Both talk and building are cooling."
    if build > talk:
        return "Building is growing even faster than the talk."
    return "The talk is running ahead of the building."


def window_label(end: date) -> str:
    """The momentum window, e.g. 'Mar–May 2026 vs a year earlier'."""
    start = add_months(end, -2)
    first = start.strftime("%b") if start.year == end.year else month_label(start)
    return f"{first}–{month_label(end)} vs a year earlier"


def preset_range(preset: str, first: date, last: date) -> tuple[date, date]:
    """A preset's (start, end): the last N months of data, or all of it."""
    months = RANGE_PRESETS[preset]
    start = first if months is None else max(first, add_months(last, -(months - 1)))
    return start, last


def range_label(start: date, end: date) -> str:
    """The dates a range covers, as 'Jun 2021 – May 2026'."""
    return f"{month_label(start)} – {month_label(end)}"


def range_problem(start: date, end: date) -> str | None:
    """Why a custom range can't be searched, or None if it can."""
    if end < start:
        return "The end month comes before the start month."
    if add_months(start, MIN_MONTHS - 1) > end:
        return f"Pick a range of at least {MIN_MONTHS} months."
    return None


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
    return text if typical is None else f"{text} · Typical topic, same dates: {typical:.2f}×"


THIN = "Thin data"


def counts_sentence(start: int, end: int, unit: str) -> str:
    """The counts behind a growth figure: its start and end 3-month windows."""
    return f"Based on {start:,} {unit} in the first 3 months and {end:,} in the last 3."


def tiles(result: SearchResult, typical: float | None = None) -> tuple[Tile, Tile, Tile]:
    """The three headline tiles, each captioned with what its number is made of.

    A side resting on fewer than MIN_STORIES stories or MIN_REPOS repos at either end
    gets a Thin data flag; so does the talk-vs-building tile when either side does.
    One repo with more than CONCENTRATION of the pushes flags the GitHub tile too.
    """
    first, last = result.months[0], result.months[-1]
    span = f"3-month average, {month_label(result.start)} – {month_label(result.end)}"
    hn_thin = min(result.hn_start_stories, result.hn_end_stories) < MIN_STORIES
    gh_thin = min(result.gh_start_repos, result.gh_end_repos) < MIN_REPOS
    gh_flags = (THIN,) if gh_thin else ()
    gh_caption = (f"Share of all GitHub pushes: {format_share(first.gh_avg)} → "
                  f"{format_share(last.gh_avg)} ({span}). "
                  + counts_sentence(result.gh_start_repos, result.gh_end_repos, "repos"))
    share = result.top_repo_share
    if share is not None and share > CONCENTRATION and result.top_repos:
        gh_flags += (f"One repo: {share:.0%}",)
        gh_caption += f" One repo, {result.top_repos[0].name}, holds {share:.0%} of matched pushes."
    return (
        Tile("Hacker News growth", format_growth(result.hn_growth),
             f"Share of all HN stories: {format_share(first.hn_avg)} → "
             f"{format_share(last.hn_avg)} ({span}). "
             + counts_sentence(result.hn_start_stories, result.hn_end_stories, "stories"),
             (THIN,) if hn_thin else ()),
        Tile("GitHub growth", format_growth(result.gh_growth), gh_caption, gh_flags),
        Tile("Talk vs. building", format_ratio(result.signal_to_code_now),
             talk_vs_building(result.signal_to_code_now, typical),
             (THIN,) if hn_thin or gh_thin else ()),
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

**Talk vs. building.** (1 + talk growth) ÷ (1 + building growth). It's often above 1,
because GitHub keeps filling with repos whose names mention no technology, so
compare it with the typical topic for the same dates (shown on the tile), not with 1.

**The verdict.** Your topic is compared with up to {market_terms} everyday tech topics
(those with enough data for your dates), from every start month that leaves at least
2 years to the end. The tile looks at one start month; the verdict looks at all of
them, so a tile can look unusual while the verdict reads typical. A talk-ahead or
building-ahead verdict is shown only when your topic is more extreme than 9 in 10 of
them.

**AI-suggested terms.** ✦ Suggest terms asks Claude for search terms, and you
choose which to keep. Newer product names can make growth look bigger than interest
really grew, so terms coined after your start month, or whose older matches likely
mean something else, come unchecked.

**What's left out.** Bot accounts, and automated repos (scripts that push thousands of
times a month) unless you switch them on.

**Blind spots.** Hacker News leans toward software and startups. Much industrial work
happens off GitHub. Mature tools rarely appear in new repo names. Projects named
without your term are missed. Data covers Jan 2015 – May 2026.

**Sources.** Hacker News (Algolia API) and GH Archive (via Google BigQuery).
Searches are logged without IP addresses or personal data, to improve the tool.
"""


def our_data_text(market_terms: int) -> str:
    """The Our data page, as Markdown (Nov 4; facts from docs/DATA_NOTES.md)."""
    return f"""\
Buzz vs. Build compares how much a technology is **talked about** with how much it
is **built**, month by month. This page explains where those numbers come from,
what they leave out, and how to use them in a decision.

### At a glance

| | Talk | Building |
| --- | --- | --- |
| **Source** | Hacker News, via the Algolia HN Search API | GH Archive (the public log of GitHub activity), via Google BigQuery |
| **What's counted** | Stories whose titles match your search | Pushes (code uploads) to repos whose names match |
| **Size** | About 4.8 million stories since 2006 | About 19 million repos with 2 or more human contributors |
| **Months shown** | Jan 2015 – May 2026 | Jan 2015 – May 2026 |

Data is monthly. It is not yet refreshed automatically; the GitHub side ends in
May 2026 for the reason below.

### Where the data comes from

**Hacker News** is a news site run by Y Combinator where engineers, founders, and
investors share and discuss tech stories. It is an early signal of what the tech
industry is paying attention to. We use every story's title; comments aren't
counted.

**GitHub** hosts most of the world's public software projects. GH Archive records
every public event on GitHub. We count **pushes**, each one a batch of code changes
uploaded to a project, as the measure of building. Only public projects are
included.

### What we count, and what we leave out

- **Matches are by name.** A story matches when its title contains your words; a repo
  matches when its name (owner/project) does. Code, descriptions, and comments
  aren't searched. Whole words only; commas mean OR; a leading minus leaves a word out.
- **Bots are removed.** Accounts whose names end in "[bot]", GitHub's marker for
  automated apps such as dependabot, are dropped.
- **Data cleansing: test systems and bot accounts are removed.** Some accounts
  create throwaway repos by the hundred thousand (automated test systems, coding
  bootcamp labs, book mirrors), and some bots have names that don't end in
  "[bot]". About 800,000 such repos (4% of all, 0.7% of pushes) are dropped from
  matches and from the GitHub totals, even when automated repos are switched on.
- **Solo projects are removed.** A repo counts only if 2 or more people pushed code
  or opened pull requests in it in at least one month, so one-person experiments
  don't swamp the signal.
- **Automated repos are left out by default.** Some repos are updated by scripts,
  not people: package indexes, mirrors, status feeds. A repo is treated as automated
  when its typical month has more than 300 pushes per contributor. They are 0.02% of
  repos but 16% of pushes. A switch under each chart puts them back in.
- **Nothing before 2015.** Older GitHub records lack the project owner's name, which
  would make matches jump in January 2015 for reasons that have nothing to do with
  the topic.

### How to read the numbers

- **Share, not counts.** Hacker News and GitHub both grew a lot, so raw counts
  mostly show that growth. We use the topic's **share** of all stories (or pushes)
  that month.
- **3-month average.** Each share is averaged with the two months before it, to
  smooth out one-off spikes. So the index can dip in a month when that month's
  share rose.
- **Index (start = 100).** Both lines start at 100 in your first month. A line at 150
  means that share is 50% higher than at the start.
- **Talk vs. building.** The Hacker News index divided by the GitHub index. Above 1,
  talk grew faster than building. It often sits above 1 for every topic, because
  GitHub keeps filling with projects whose names mention no technology, so compare
  it with the typical topic shown on the tile, not with 1.
- **The verdict.** Your topic is ranked against up to {market_terms} everyday tech
  topics over the same dates. It reads **talk ahead** or **building ahead** only when
  your topic is more extreme than 9 in 10 of them, and only for ranges of 3 years
  or more.

### Categories and 12-month change

The **Browse by category** chips group 168 topics into 13 domains, each a
technology developers build with. Each table ranks its topics by **12-month
change**: the topic's share (3-month average) for the latest months of data
against the same months a year earlier, on each platform.

- **Compared with the typical topic.** Over the past year the typical topic's
  share fell on both sites, as AI took a bigger slice of each; each table's
  caption shows by how much. A side reads **outpacing** when it beats 4 in 5
  typical topics, and **lagging** when it trails 4 in 5. So a small rise can be
  outpacing, and a small fall can be typical.
- **Quiet:** Hacker News barely covers some technologies, hardware and
  industrial tools especially, that are busy on GitHub. A topic with fewer than
  50 stories but at least 200 repos in the year is rated on GitHub building
  alone: its Talk cell reads Quiet, and its search shows the GitHub line with
  building growth compared with the typical topic's. Typed searches with too
  little talk get the same view.
- **Thin data:** fewer than 50 repos, fewer than 50 stories and 200 repos, or
  one repo with more than half the matched pushes, so no label.
- **New this year:** no talk or no building a year earlier, so there's no change
  to measure yet.
- **The cards on the Search page** show the topics where talk and building pull
  apart the most, among those with at least 100 stories and 100 repos in the year
  (never a quiet topic).
- Clicking a topic opens its full chart over the longest range its data supports.

### Using it in a decision

**Good for:** spotting when attention and developer adoption pull apart, comparing
two technologies on the same footing, and checking whether a trend you're hearing
about shows up in what developers are building.

**Use with care:**
- Hacker News leans toward software and startups. Hardware, biotech, and industrial
  topics are under-represented.
- Much enterprise and industrial work happens in private code, which GitHub's public
  data can't see.
- Mature tools rarely appear in new project names, so established technologies can
  look flat.
- Projects named without your words are missed. Try several terms (✦ Suggest terms
  helps).
- The numbers show what moved together, not what caused what.

**Citing it:** "Buzz vs. Build (buzzvsbuild.com), Hacker News and GH Archive data
through May 2026." Every search has a **Download data (CSV)** button with the
monthly numbers behind the chart.

### Why GitHub data ends in May 2026

In mid-2025, GH Archive's record of pull requests began collapsing (from about
345,000 a day to about 7,000 by July 2026), and our 2-contributor rule partly
depends on them. After May 2026, too many real projects drop out for the numbers to
be trusted. Push records continue, and a fix that counts contributors from pushes
alone is planned. (A separate one-time drop of about 28% in all GitHub events in
June 2025 mostly cancels out, because every number here is a share.)

### Privacy

Searches are logged (the words, dates, and settings, with the time to the minute)
to improve the tool. No IP addresses, accounts, or other personal data are kept.
"""


def chart_data(result: SearchResult) -> pd.DataFrame | None:
    """Buzz-vs-code rows (month, series, index); None if either index is missing.

    search() sets an index for every month or for none, so the first row decides.
    """
    first = result.months[0] if result.months else None
    if first is None or first.hn_index is None or first.gh_index is None:
        return None
    rows = [{"month": r.month, "series": HN, "index": r.hn_index} for r in result.months]
    rows += [{"month": r.month, "series": GH, "index": r.gh_index} for r in result.months]
    return pd.DataFrame(rows)


BUILDING_CHART_CAPTION = ("The line starts at 100. A line at 150 means that share is 50% "
                          "higher than at the start.")


def building_chart_data(result: SearchResult) -> pd.DataFrame | None:
    """The building-only chart's rows (month, series, index): GitHub alone; None without it."""
    if not result.months or result.months[0].gh_index is None:
        return None
    return pd.DataFrame([{"month": r.month, "series": GH, "index": r.gh_index}
                         for r in result.months])


TALK_AHEAD, BUILDING_AHEAD = "Talk ahead of typical", "Building ahead of typical"
RATIO_SUBTITLE = ("Above the line, talk is ahead of the typical tech topic over the same "
                  "dates; below it, building is ahead. Measured by quarter from your start "
                  "month (log scale). The verdict checks every start month, so the two can "
                  "differ.")
VOLUME_SUBTITLE = ("Matched Hacker News stories and GitHub pushes per quarter: how much "
                   "evidence sits behind each point.")


def quarter_ends(result: SearchResult) -> list[date]:
    """Quarter-end months (Mar, Jun, Sep, Dec) after the start, plus the last month."""
    months = [row.month for row in result.months[1:] if row.month.month % 3 == 0]
    if len(result.months) > 1 and result.months[-1].month not in months:
        months.append(result.months[-1].month)
    return months


def ratio_bars(result: SearchResult, typical: dict[date, float]) -> pd.DataFrame | None:
    """Per quarter: the topic's ratio over the typical topic's, both ratios, and the side.

    vs_typical is 1 when the topic matches the typical topic; above 1, talk is ahead.
    Quarters without a typical value, or without a positive ratio (a log scale
    can't show 0), are left out; None if none remain.
    """
    rows = {row.month: row for row in result.months}
    data = []
    for month in quarter_ends(result):
        ratio = rows[month].signal_to_code
        if month not in typical or not ratio:
            continue
        vs_typical = ratio / typical[month]
        data.append({"quarter": month, "vs_typical": vs_typical, "ratio": ratio,
                     "typical": typical[month],
                     "side": TALK_AHEAD if vs_typical > 1 else BUILDING_AHEAD})
    return pd.DataFrame(data) if data else None


CSV_COLUMNS = ("Month", "Hacker News stories", "GitHub pushes",
               "Hacker News share of all stories (%)", "GitHub share of all pushes (%)",
               "Hacker News index (start = 100)", "GitHub index (start = 100)",
               "Talk vs. building (HN index / GitHub index)")


def _cell(value: float | None, digits: int) -> str:
    """A rounded number for the CSV, or an empty cell when there's no value."""
    return "" if value is None else str(round(value, digits))


def csv_data(result: SearchResult) -> str:
    """The search's monthly numbers as CSV text, one row per month (Nov 4 download)."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    for r in result.months:
        writer.writerow([r.month.strftime("%Y-%m"), r.hn_stories, r.gh_pushes,
                         f"{r.hn_share * 100:.4g}", f"{r.gh_share * 100:.4g}",
                         _cell(r.hn_index, 1), _cell(r.gh_index, 1),
                         _cell(r.signal_to_code, 3)])
    return out.getvalue()


def csv_file_name(terms: str, start: date, end: date, include_automated: bool) -> str:
    """A file name that says what was searched, e.g. buzz-vs-build_rust_2021-06_to_2026-05.csv."""
    slug = re.sub(r"[^a-z0-9]+", "-", terms.lower()).strip("-")[:40].strip("-") or "search"
    extra = "_with-automated" if include_automated else ""
    return (f"buzz-vs-build_{slug}_{start.strftime('%Y-%m')}_to_"
            f"{end.strftime('%Y-%m')}{extra}.csv")


def volume_bars(result: SearchResult) -> pd.DataFrame | None:
    """Matched HN stories and GitHub pushes summed per calendar quarter of the range.

    Each quarter is labeled by its last month in the range; None when nothing matched.
    """
    totals: dict[date, list[int]] = {}
    for row in result.months:
        quarter_end = date(row.month.year, (row.month.month - 1) // 3 * 3 + 3, 1)
        label = min(quarter_end, result.end)
        stories, pushes = totals.setdefault(label, [0, 0])
        totals[label] = [stories + row.hn_stories, pushes + row.gh_pushes]
    if not any(stories or pushes for stories, pushes in totals.values()):
        return None
    return pd.DataFrame([{"quarter": q, "hn_stories": s, "gh_pushes": p}
                         for q, (s, p) in totals.items()])


def story_list(stories: tuple[StoryMatch, ...]) -> str:
    """Top stories as a numbered Markdown list linking to each HN discussion."""
    if not stories:
        return NO_MATCHES
    return "\n".join(
        f"{i}. [{escape_markdown(s.title)}]({s.hn_url}) · {s.points:,} points · {s.created_at:%b %Y}"
        for i, s in enumerate(stories, 1))


def repo_list(repos: tuple[RepoMatch, ...]) -> str:
    """Top repos as a numbered Markdown list linking to each repo on GitHub."""
    if not repos:
        return NO_MATCHES
    return "\n".join(
        f"{i}. [{escape_markdown(r.name)}]({r.url}) · {r.pushes:,} pushes"
        for i, r in enumerate(repos, 1))


def automated_note(result: SearchResult) -> str | None:
    """The line saying which automated repos were left out (or included); None if none matched."""
    count = result.automated_repos
    if not count:
        return None
    verb = "Including" if result.include_automated else "Left out"
    repos = "1 automated repo" if count == 1 else f"{count:,} automated repos"
    share = result.automated_share or 0.0
    shown = "under 1%" if share < 0.01 else f"{share:.0%}"
    names = ", ".join(escape_markdown(name) for name in result.automated_names)
    # "such as" only when some matched automated repos go unnamed.
    joiner = ", such as " if count > len(result.automated_names) else ": "
    return (f"{verb} {repos} ({shown} of matched pushes){joiner}{names}. "
            "These are pushed by scripts, not people.")


CAVEAT = ("Past activity compared with {terms} everyday tech topics; not a forecast. "
          "Hacker News leans toward software and startups, much industrial work happens "
          "off GitHub, and mature tools appear less often in new repo names.")
REASONS = {
    "missing_index": "Talk or building is missing at the start of the range.",
    "thin_hn": (f"Too little Hacker News talk (fewer than {MIN_STORIES} stories at the start "
                "or end of the range)."),
    "thin_repos": (f"Too few GitHub repos (fewer than {MIN_REPOS} at the start or end of "
                   "the range)."),
}


@dataclass(frozen=True)
class VerdictBlock:
    """The bordered verdict: headline, detail, what it means, and the caveat."""

    headline: str
    detail: str
    meaning: str
    caveat: str


def verdict_block(v: Verdict) -> VerdictBlock | None:
    """The bordered block for a talk-ahead or building-ahead verdict; None otherwise."""
    if v.kind not in ("talk_ahead", "building_ahead"):
        return None
    span = (f"across {v.usable} start months, "
            f"{month_label(v.first_start)} – {month_label(v.last_start)}")
    caveat = CAVEAT.format(terms=v.compared)
    if v.kind == "talk_ahead":
        return VerdictBlock(
            "Talk is outpacing building",
            f"Talk has grown faster relative to building than for {v.talk_rank:.0%} of "
            f"typical tech topics ({span}).",
            "Interest is running ahead of real work more than usual. Before committing "
            "budget, look for production use; the repos below show who's building.",
            caveat)
    return VerdictBlock(
        "Building is outpacing talk",
        f"Building has grown faster relative to talk than for {v.building_rank:.0%} of "
        f"typical tech topics ({span}).",
        "Developers are adopting this faster than the conversation suggests. That can be "
        "an early sign of real adoption.",
        caveat)


def verdict_line(v: Verdict, result: SearchResult) -> str | None:
    """The muted line shown instead of a block; None for verdicts and a missing market."""
    if v.kind == "typical":
        return "Talk and building are moving like a typical tech topic."
    if v.kind == "short_range":
        return "Pick a range of at least 3 years to see a verdict."
    if v.kind == "not_enough_history":
        return ("No verdict. Too few months have both talk and building to compare. "
                "Try a later start month.")
    if v.kind != "not_enough_evidence":
        return None
    sentences = []
    for reason in v.reasons:
        if reason == "concentrated":
            sentences.append(f"One repo makes up {result.top_repo_share:.0%} of matched GitHub "
                             f"pushes ({escape_markdown(result.top_repos[0].name)}).")
        else:
            sentences.append(REASONS[reason])
    if v.reasons == ("thin_hn",) and v.gh_growth is not None:
        sentences.append(f"GitHub building changed {format_growth(v.gh_growth)}.")
    return "No verdict. " + " ".join(sentences)


# The building-only view (taxonomy v2): plenty of GitHub building, too little HN talk.
QUIET_TILE = "Too quiet"
BUILDING_ONLY_NOTE = ("Too little Hacker News talk to compare ({n} stories in this range), "
                      "so this topic is rated on GitHub building.")
BUILDING_ONLY_VERDICT = ("Building only: too little Hacker News talk for a talk-vs-building "
                         "verdict. Building {growth} over these dates")


QUIET_STORIES = 50     # stories a year below which talk is "quiet" (the chips' rule too)


def yearly_stories(result: SearchResult) -> float:
    """Matched HN stories in the range's last 12 months (scaled up for shorter ranges)."""
    recent = result.months[-12:]
    return sum(m.hn_stories for m in recent) * 12 / len(recent) if recent else 0.0


def building_only(result: SearchResult) -> bool:
    """True when talk is too quiet to compare but building is solid, and GitHub has an index.

    Quiet means too thin for a verdict and under QUIET_STORIES stories in the
    range's last 12 months: the same rule as the category chips, so a topic
    with steady but modest talk (Django) keeps both lines. Solid building
    means enough repos and no repo with more than half the pushes. The HN index
    may be missing (no talk at all at the start): that topic is still rated on
    building rather than shown with no chart.
    """
    reasons = evidence_reasons(result)
    has_building = bool(result.months) and result.months[0].gh_index is not None
    return ("thin_hn" in reasons and yearly_stories(result) < QUIET_STORIES
            and not {"thin_repos", "concentrated"} & set(reasons) and has_building)


def range_stories(result: SearchResult) -> int:
    """Matched HN stories from start to end."""
    return sum(m.hn_stories for m in result.months)


def building_only_note(result: SearchResult) -> str:
    """The line above the building-only chart, with the range's story count."""
    return BUILDING_ONLY_NOTE.format(n=f"{range_stories(result):,}")


def building_only_tiles(result: SearchResult,
                        typical_growth: float | None = None) -> tuple[Tile, Tile, Tile]:
    """GitHub growth (against the typical topic's), active repos, and HN stories flagged thin."""
    gh = tiles(result)[1]
    if typical_growth is not None:
        gh = Tile(gh.label, gh.value,
                  f"{gh.caption} Typical topic, same dates: {format_growth(typical_growth)}.",
                  gh.flags)
    repos = Tile("Active repos", f"{result.gh_start_repos:,} → {result.gh_end_repos:,}",
                 "Repos with pushes in the first 3 months and the last 3.")
    stories = Tile("Hacker News stories", f"{range_stories(result):,}",
                   "Matched stories in this range: too few to compare with building, "
                   "so this topic is rated on GitHub building.", (THIN,))
    return gh, repos, stories


# The result page's new charts (redesign, Nov 6; docs/specs/2026-11-06-result-page-redesign-design.md).
VS_TYPICAL_CAPTION = ("Each month: above the line, talk is ahead of the typical tech topic over the "
                      "same dates; below it, building is. Gaps are months with no matched stories.")
PROJECTS_CAPTION = "Repos with pushes in the past 3 months, month by month: {first} → {last}."
WHO_CAPTION = "Share of matched GitHub pushes, {start} – {end}. The top {k} of {n} repos hold {share}."
WHO_TOP = 6


def vs_typical_rows(result: SearchResult, typical: dict[date, float]) -> pd.DataFrame | None:
    """Per month, the topic's talk-vs-building ratio over the typical topic's (None = a gap).

    None when no month has both, for example when the reference file is missing.
    """
    values = []
    for r in result.months:
        t = typical.get(r.month)
        values.append(r.signal_to_code / t if r.signal_to_code and t else None)
    if all(v is None for v in values):
        return None
    return pd.DataFrame({"month": [r.month for r in result.months], "vs_typical": values})


def projects_rows(result: SearchResult) -> pd.DataFrame | None:
    """Per month, matched repos with pushes in the trailing 3 months; None without GitHub data."""
    if not result.months or result.months[0].gh_index is None:
        return None
    return pd.DataFrame({"month": [r.month for r in result.months],
                         "repos": [r.gh_repos for r in result.months]})


def projects_caption(result: SearchResult) -> str:
    """The projects chart's caption: the first and last month's counts."""
    return PROJECTS_CAPTION.format(first=f"{result.months[0].gh_repos:,}",
                                   last=f"{result.months[-1].gh_repos:,}")


@dataclass(frozen=True)
class WhoRow:
    """One bar in "Who's building it": a repo (url set) or everyone else (url None)."""

    name: str
    url: str | None
    share: float


def whos_building(result: SearchResult, top: int = WHO_TOP) -> tuple[WhoRow, ...]:
    """The top repos' shares of matched pushes in range, then everyone else; empty without any."""
    total = sum(r.gh_pushes for r in result.months)
    if not result.top_repos or total <= 0:
        return ()
    rows = [WhoRow(repo.name, repo.url, repo.pushes / total) for repo in result.top_repos[:top]]
    others = result.gh_range_repos - len(rows)
    if others > 0:
        rows.append(WhoRow(f"Everyone else ({others:,} repos)", None,
                           max(0.0, 1 - sum(r.share for r in rows))))
    return tuple(rows)


def who_caption(result: SearchResult, rows: tuple[WhoRow, ...]) -> str:
    """The "Who's building it" caption: the range, and the shown repos' combined share."""
    shown = [r for r in rows if r.url is not None]
    return WHO_CAPTION.format(start=month_label(result.start), end=month_label(result.end),
                              k=len(shown), n=f"{max(result.gh_range_repos, len(shown)):,}",
                              share=f"{sum(r.share for r in shown):.0%}")


def whos_building_html(rows: tuple[WhoRow, ...]) -> str:
    """The bars as HTML: each name on its own line above its bar; names and links escaped."""
    widest = max((r.share for r in rows), default=0) or 1
    out = []
    for r in rows:
        name = html.escape(r.name)
        label = (f'<a href="https://github.com/{html.escape(quote(r.name, safe="/"))}" '
                 f'target="_blank" rel="noopener">{name}</a>' if r.url else name)
        cls = "bvb-who-bar" if r.url else "bvb-who-bar bvb-who-rest"
        out.append(f'<div class="bvb-who-row"><div class="bvb-who-name">{label}</div>'
                   f'<div class="bvb-who-track"><div class="{cls}" '
                   f'style="width:{r.share / widest * 100:.1f}%"></div>'
                   f'<span>{r.share:.0%}</span></div></div>')
    return '<div class="bvb-who">' + "".join(out) + "</div>"

def building_only_verdict(result: SearchResult, typical_growth: float | None) -> str:
    """The building-only verdict card: building growth against the typical topic's."""
    text = BUILDING_ONLY_VERDICT.format(growth=format_growth(result.gh_growth))
    if typical_growth is None:
        return text + "."
    return f"{text}; the typical topic {format_growth(typical_growth)}."


ASSIST_EMPTY = "Type a topic first, then ask for suggestions."
ASSIST_FAILED = "Suggestions aren't available right now. Search still works as usual."
ASSIST_VISITOR_LIMIT = "You've reached 10 suggestions this hour. Search still works as usual."
ASSIST_DAILY_LIMIT = "Suggestions are paused for today. Search still works as usual."
ASSIST_TOO_LONG = "Keep the topic under 100 characters to get suggestions."
# 20 a day fits the $5 monthly Console cap at Sonnet's ~$0.008 a suggestion (Oct 14 review).
VISITOR_PER_HOUR, PER_DAY = 10, 20
MAX_TOPIC = 100              # characters sent for suggestions; longer costs more per call


def topic_key(text: str) -> str:
    """A topic as the suggestion cache keys it: lowercased, spaces collapsed."""
    return " ".join(text.lower().split())


def _story(n: int) -> str:
    return f"{n:,} story" if n == 1 else f"{n:,} stories"


def _repo(n: int) -> str:
    return f"{n:,} repo" if n == 1 else f"{n:,} repos"


def count_label(stories: int, repos: int) -> str:
    """'310 stories · 1,200 repos' for one suggested term."""
    return f"{_story(stories)} · {_repo(repos)}"


def suggestion_summary(n: int, stories: int, repos: int) -> str:
    """The panel's total line; '~' because one story can match two terms."""
    terms = "1 term" if n == 1 else f"{n} terms"
    hn = f"{stories:,} HN story" if stories == 1 else f"{stories:,} HN stories"
    return f"{terms} · ~{hn} · ~{_repo(repos)}"


def suggestion_query(include: list[str], exclude: list[str]) -> str:
    """The search-box text for the chosen terms: 'a, b, -c'."""
    return ", ".join([*include, *(f"-{term}" for term in exclude)])


def limit_message(stamps: list[float], now: float, used_today: int) -> str | None:
    """Why a new (uncached) suggestion can't run now, or None if it can."""
    if used_today >= PER_DAY:
        return ASSIST_DAILY_LIMIT
    if sum(now - stamp < 3600 for stamp in stamps) >= VISITOR_PER_HOUR:
        return ASSIST_VISITOR_LIMIT
    return None


AI_TERMS_NOTE = ("Terms suggested by AI and chosen by you. Growth can reflect new words "
                 "being coined; see How this works.")
# Our data showing a term this many years before the model's "in use since" year
# suggests an older, unrelated meaning (pinecone: repos from 2013, the database from ~2021).
OLDER_MEANING_YEARS = 2


@dataclass(frozen=True)
class TermCheck:
    """How one suggested include term starts in the panel, and why."""

    checked: bool
    note: str | None              # why it's unchecked, shown under the checkbox
    side: str | None              # "HN titles only" or "GitHub repos only"
    first: date | None            # the later side's first month of steady use
    new_since: date | None = None  # when a new term arrived; feeds the fair start


def _new(text: str) -> str:
    return f"New since {text}: counting it would turn its arrival into growth."


def term_check(since: int | None, hn_first: date | None, gh_first: date | None,
               stories: int, repos: int, start: date) -> TermCheck:
    """Whether a suggested term starts checked (Oct 15 integrity checks).

    Unchecked when it has no matches; when our data shows it years before the model
    says it came into use (an older meaning); or when it was coined around or after
    the start month (its arrival would count as growth). An old word that only got
    popular later stays checked: more use of it is real growth in talk. A term too
    rare to show steady use is judged by the model's year alone.
    """
    firsts = [d for d in (hn_first, gh_first) if d is not None]
    first = max(firsts, default=None)
    if not (stories or repos):
        return TermCheck(False, "No matches in our data", None, first)
    side = ("HN titles only" if not repos else "GitHub repos only" if not stories else None)
    earliest = min(firsts, default=None)
    if since is not None and earliest is not None and earliest.year <= since - OLDER_MEANING_YEARS:
        return TermCheck(False, f"Matches since {earliest.year}, but the term dates from "
                                f"~{since}; older matches may mean something else.", side, first)
    coined_lately = since is None or since >= start.year - 1
    if first is not None and first > start and coined_lately:
        return TermCheck(False, _new(month_label(first)), side, first, new_since=first)
    if first is None and since is not None and since >= start.year:
        return TermCheck(False, _new(f"~{since}"), side, first, new_since=date(since, 1, 1))
    return TermCheck(True, None, side, first)


def fair_start(firsts: list[date], end: date) -> date | None:
    """The month every new term exists by, if that still leaves a range search can run."""
    latest = max(firsts, default=None)
    if latest is None or latest > add_months(end, -(MIN_MONTHS - 1)):
        return None
    return latest


def start_label(month: date) -> str:
    """The button that moves the start month so every suggested term exists."""
    return f"Start from {month_label(month)} so every term exists"

