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
from typing import NamedTuple
from datetime import date, datetime

import pandas as pd

from app.style import LIGHT, PLOT_FONT
from core.browse import Finding
from core.metrics import add_months
from core.query import parse_query
from core.search import (CONCENTRATION, LAST_MONTH, MIN_MONTHS, MIN_NEW_REPOS,
                         MIN_REPOS, MIN_STORIES, RepoMatch, SearchResult, StoryMatch,
                         last_judged_year)
from core.takeaways import (GH, HN, WHO_TOP, Callout, Takeaway,  # moved Dec 17
                            ahead_runs, format_growth, format_push_share, stuck_years)
from core.verdict import evidence_reasons

DASH = "—"
NO_MATCHES = "No matches."
# The buzz chart's legend names what each line counts (Dec 3 feedback).
LEGEND = {HN: "Hacker News stories", GH: "GitHub pushes"}
# One-click searches for first-time visitors, each with its time range (chosen
# Oct 13; ranges Nov 4). Blockchain shows building ahead of the typical topic, Python
# a typical result. LLM uses 3 years: it barely existed before 2023, so over 5 years
# it grew from almost nothing (+5,000,000% on GitHub) and showed only a guardrail.
TRY_CHIPS = (("Blockchain", "blockchain", "Past 5 years"),
             ("Python", "python", "Past 5 years"),
             ("LLM", "llm, large language model", "Past 3 years"))
# Time-range presets (Nov 4), counted back from the last month of data; None = all
# of it. "(chart only)" left the short ones' names on Nov 11 (the verdict went Nov 6).
RANGE_PRESETS = {"Past year": 12, "Past 2 years": 24,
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


SPARK_TALK, SPARK_BUILD = LIGHT["talk"], LIGHT["build"]   # an <img> can't read CSS colors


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
                  label: str, css_class: str = "bvb-spark") -> str:
    """The sparkline as an <img> (st.html strips inline <svg>); label is our own topic name."""
    encoded = base64.b64encode(sparkline_svg(talk, build, width, height).encode()).decode()
    return (f'<img class="{css_class}" src="data:image/svg+xml;base64,{encoded}" '
            f'alt="{html.escape(label)}: talk and building over two years">')


def window_label(end: date) -> str:
    """The momentum window, e.g. 'Mar–May 2026 vs a year earlier'."""
    start = add_months(end, -2)
    first = start.strftime("%b") if start.year == end.year else month_label(start)
    return f"{first}–{month_label(end)} vs a year earlier"


def preset_range(preset: str, first: date, last: date) -> tuple[date, date]:
    """A preset's (start, end): the same month N months back through the last month (N months of change), or all of it."""
    months = RANGE_PRESETS[preset]
    start = first if months is None else max(first, add_months(last, -months))
    return start, last


# The topic page's address (Nov 10): presets as short slugs, custom ranges as months.
RANGE_SLUGS = {"Past year": "1y", "Past 2 years": "2y",
               "Past 3 years": "3y", "Past 5 years": "5y", "Past 10 years": "10y",
               "All (since 2015)": "all"}


def preset_for(start: date, end: date, first: date, last: date) -> str:
    """The preset whose range is exactly start..end, or CUSTOM."""
    return next((p for p in RANGE_PRESETS if preset_range(p, first, last) == (start, end)), CUSTOM)


def range_params(start: date, end: date, first: date, last: date) -> dict[str, str]:
    """A range for the address: {"range": slug} for a preset, else start and end months."""
    preset = preset_for(start, end, first, last)
    if preset != CUSTOM:
        return {"range": RANGE_SLUGS[preset]}
    return {"start": f"{start:%Y-%m}", "end": f"{end:%Y-%m}"}


def _month_param(text: str | None) -> date | None:
    """'2020-01' as date(2020, 1, 1), or None if it isn't a month."""
    try:
        return datetime.strptime(text or "", "%Y-%m").date().replace(day=1)
    except ValueError:
        return None


def range_from_params(params, first: date, last: date) -> tuple[str, date, date]:
    """The address's range as (preset, start, end); anything malformed or outside the data
    falls back to DEFAULT_PRESET, so a bad link still opens."""
    slug = params.get("range")
    preset = next((p for p, s in RANGE_SLUGS.items() if s == slug), None)
    if preset is not None:
        return (preset, *preset_range(preset, first, last))
    start, end = _month_param(params.get("start")), _month_param(params.get("end"))
    if (start and end and first <= start and end <= last
            and range_problem(start, end) is None):
        return preset_for(start, end, first, last), start, end
    return (DEFAULT_PRESET, *preset_range(DEFAULT_PRESET, first, last))


def topic_title(text: str, labels: dict) -> str:
    """The topic page's heading: the category topic's label when the parsed terms match one,
    else the first term with a capital, else the text as typed (it doesn't parse)."""
    try:
        query = parse_query(text)
    except ValueError:
        return text.strip()
    if query in labels:
        return labels[query]
    first = query.include[0]
    return first[:1].upper() + first[1:]


def back_line(source: str | None, category: str | None) -> list[tuple[str, str, str | None]]:
    """The topic page's back links as (label, page, cat): where the visitor came from."""
    if source == "category":
        line = [("← Categories", "categories", None)]
        return line + [(category, "categories", category)] if category else line
    if source == "all":
        return [("← Categories", "categories", None), ("All topics", "categories", "all")]
    return [("← Home", "home", None)]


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
        name = escape_markdown(result.top_repos[0].name)     # st.caption renders Markdown
        gh_caption += f" One repo, {name}, holds {share:.0%} of matched pushes."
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

**Repos that stuck.** Of the repos that started on your topic each year (a repo's first
month with pushes, from 2016), the share that pushed again 12 to 23 months later, beside
the typical topic's share for the same year. Start years from 2024 are too recent to
judge, and a year needs 50 new repos.

**Thin data.** A small "Thin data" flag beside a tile means its number rests on
fewer than 30 stories or 30 repos in the first or last 3 months of your range, so a
few more or fewer would move it a lot. Each tile says how many it rests on.

**The typical topic.** Up to {market_terms} everyday tech topics with enough data for
your dates. The talk-vs-building tile and the "Talk vs. building, against the typical
topic" chart compare your topic with them over the same dates.

**AI-suggested terms.** Suggest terms asks Claude for search terms, and you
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
  repos but 16% of pushes. The **Include automated repos** switch
  in the main chart's corner puts them back in.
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
- **Repos that stuck.** A repo starts in its first month with pushes (from 2016; our
  GitHub data begins in 2013, so it's new) and is still active if it pushed again
  12 to 23 months later. The tile shows that share for each start year in your range, beside
  the typical topic's. Years from 2024 are too recent to judge, a year needs 50 new
  repos, and automated repos are always left out. Unlike the shares, it can't be pulled
  down by another field growing: it compares a topic's repos only with themselves.
- **Thin data.** A tile's "Thin data" flag means its number
  rests on fewer than 30 stories or 30 repos in the first or last 3 months of the
  range, so a few more or fewer would move it a lot. Each tile shows the counts.
- **The typical topic.** Your topic is compared with up to
  {market_terms} everyday tech topics over the same dates: on the talk-vs-building
  tile, and month by month in the "Talk vs. building, against the typical topic" chart.

### Categories and 12-month change

The **Categories** tab groups 168 topics into 13 domains, each a technology
developers build with. Each domain has a tile that opens its table, and the last
tile opens all 168 topics in one table. Tables show each topic's **12-month
change**: its share (3-month average) for the latest months of data against the
same months a year earlier, on each platform. They open with the biggest movers
first and can be sorted by talk, building, or stories.

- **Compared with the typical topic.** Over the past year the typical topic's
  share fell on both sites, as AI took a bigger slice of each; the note above
  each table shows by how much. A side reads **outpacing** when it beats 4 in 5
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
- **Biggest gap:** each category's tile names the topic whose talk and building
  pull apart the most (never a quiet or unlabeled topic).
- Clicking a topic opens its full chart over the past 5 years, or a shorter range
  when its data starts later.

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
- Projects named without your words are missed. Try several terms (Suggest terms
  helps).
- The numbers show what moved together, not what caused what.

**Citing it:** "Buzz vs. Build (buzzvsbuild.com), Hacker News and GH Archive data
through May 2026."

### Why GitHub data ends in May 2026

GH Archive, our GitHub source, saves GitHub's public activity feed by checking it
every few minutes. From mid-2025 it began missing events: about 28% of everything
from June 2025 (this mostly cancels out, because every number here is a share),
then most pull requests (from about 345,000 a day to about 7,000 by July 2026),
and from about August 2026 most pushes too. GitHub's own reports show activity
growing over that time, so this is a gap in the recording, not a real decline. Our
2-contributor rule partly depends on pull requests, so after May 2026 too many real
projects drop out for the numbers to be trusted. Later months need another source
for GitHub activity.

### Privacy

Searches are logged (the words, dates, and settings, with the time to the minute)
to improve the tool. No IP addresses, accounts, or other personal data are kept.
Searches by the site's owner are labeled so they can be left out.
"""


def lead_segments(months: list, talk: list[float], build: list[float]
                  ) -> list[tuple[list, list[float], list[float], str]]:
    """The shading's pieces: (months, talk, building, leader) per run of ahead_runs.

    Where the leader changes, both pieces end and start at the exact point where the
    lines cross (interpolated between the two months), so no stretch before a crossing
    is shaded in the color of the side that is still behind (review fix, Dec 17).
    """
    runs = ahead_runs(talk, build)
    pieces = [[list(months[f:l + 1]), list(talk[f:l + 1]), list(build[f:l + 1]), leader]
              for f, l, leader in runs]
    for (_, last, _), before, after in zip(runs, pieces, pieces[1:]):
        gap0, gap1 = talk[last] - build[last], talk[last + 1] - build[last + 1]
        share = gap0 / (gap0 - gap1)            # 0 ≤ share < 1: the leader changes sign here
        x = months[last] + (months[last + 1] - months[last]) * share
        y = talk[last] + (talk[last + 1] - talk[last]) * share
        before[0].append(x); before[1].append(y); before[2].append(y)
        after[0][0], after[1][0], after[2][0] = x, y, y
    return [tuple(piece) for piece in pieces]


GROWTH_SIDES = {"Hacker News growth": "talk", "GitHub growth": "build"}


def tile_key(tile: Tile, position: int) -> str:
    """A row tile's container key: growth tiles by side, so their numbers take that side's
    color whatever the order (building-only topics put GitHub growth first)."""
    side = GROWTH_SIDES.get(tile.label)
    return f"bvbcard-{side}" if side else f"bvbcard-tile-{position}"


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


def chart_units(first: date, building: bool) -> str:
    """The main chart's units line, read just above its y-axis."""
    shares = "all GitHub pushes" if building else "all Hacker News stories and all GitHub pushes"
    return f"Index ({month_label(first)} = 100) · 3-month average share of {shares}"


BUILDING_CHART_CAPTION = ("The line starts at 100. A line at 150 means that share is 50% "
                          "higher than at the start.")


def building_chart_data(result: SearchResult) -> pd.DataFrame | None:
    """The building-only chart's rows (month, series, index): GitHub alone; None without it."""
    if not result.months or result.months[0].gh_index is None:
        return None
    return pd.DataFrame([{"month": r.month, "series": GH, "index": r.gh_index}
                         for r in result.months])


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


OVERVIEW_LOADING = "The overview loads after the charts…"
ABOUT = '<div class="bvb-label bvb-ov-tag">About</div>'


def overview_html(card) -> str:
    """The rail's About box (Dec 17; the card beside the chart before): an ABOUT label, the
    title, the text, a More control, and the source line.

    Every string is escaped (the text may come from Claude). The More control is a CSS-only
    checkbox: the text is capped at about 8 lines until it's ticked, so the pinned rail
    never hides its own bottom.
    """
    if not card.source:          # the "About this search" fallback: one short line, no cap
        return (f'<div class="bvb-ov">{ABOUT}<h3 class="bvb-ov-title">{html.escape(card.title)}</h3>'
                f'<p class="bvb-ov-text bvb-ov-short">{html.escape(card.text)}</p></div>')
    return (f'<div class="bvb-ov">{ABOUT}<h3 class="bvb-ov-title">{html.escape(card.title)}</h3>'
            '<input type="checkbox" id="bvb-ov-more" class="bvb-ov-toggle">'
            f'<p class="bvb-ov-text">{html.escape(card.text)}</p>'
            '<label for="bvb-ov-more" class="bvb-ov-more">More</label>'
            f'<p class="bvb-ov-src">{html.escape(card.source)}</p></div>')


def overview_loading_html() -> str:
    """The rail's About box before the overview arrives (it loads last, after the charts)."""
    return f'<div class="bvb-ov">{ABOUT}<p class="bvb-ov-text bvb-ov-short bvb-muted">{OVERVIEW_LOADING}</p></div>'


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def standfirst_html(card) -> str:
    """The phone standfirst under the topic name (Dec 17; shown under 900px, where the rail
    is hidden): an ABOUT tag, the overview's first sentence, a CSS-only More that opens
    the rest, and the source. Every string is escaped."""
    first, *rest = _SENTENCE_END.split(card.text.strip(), maxsplit=1)
    source = (f' <span class="bvb-stand-src">{html.escape(card.source)}</span>'
              if card.source else "")
    if not rest:
        return (f'<div class="bvb-stand"><p class="bvb-stand-text"><span class="bvb-stand-tag">'
                f'About</span>{html.escape(first)}{source}</p></div>')
    return ('<div class="bvb-stand"><input type="checkbox" id="bvb-stand-more" '
            'class="bvb-stand-toggle"><p class="bvb-stand-text"><span class="bvb-stand-tag">'
            f'About</span>{html.escape(first)}<span class="bvb-stand-rest"> '
            f'{html.escape(rest[0])}</span> <label for="bvb-stand-more" '
            f'class="bvb-stand-more">More</label>{source}</p></div>')


def plain_notes(result: SearchResult) -> tuple[str, ...]:
    """The notes still shown as text: the "No … matches" ones (thin data and one repo are flags)."""
    return tuple(note for note in result.notes if note.startswith("No "))


def tile_label(tile: Tile) -> str:
    """A tile's label with its flags as orange badges (Streamlit Markdown, our own text)."""
    return tile.label + "".join(f" :orange-badge[{flag}]" for flag in tile.flags)


MATCHES_SHOWN = 10        # stories and repos listed under What matched (Nov 10 feedback)


def story_list(stories: tuple[StoryMatch, ...]) -> str:
    """The top stories as a numbered Markdown list linking to each HN discussion."""
    if not stories:
        return NO_MATCHES
    return "\n".join(
        f"{i}. [{escape_markdown(s.title)}]({s.hn_url}) · {s.points:,} points · {s.created_at:%b %Y}"
        for i, s in enumerate(stories[:MATCHES_SHOWN], 1))


def repo_list(repos: tuple[RepoMatch, ...]) -> str:
    """The top repos as a numbered Markdown list linking to each repo on GitHub."""
    if not repos:
        return NO_MATCHES
    return "\n".join(
        f"{i}. [{escape_markdown(r.name)}]({r.url}) · {r.pushes:,} pushes"
        for i, r in enumerate(repos[:MATCHES_SHOWN], 1))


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


# The building-only view (taxonomy v2): plenty of GitHub building, too little HN talk.
BUILDING_ONLY_NOTE = ("Too little Hacker News talk to compare ({n} stories in this range), "
                      "so this topic is rated on GitHub building.")
QUIET_STORIES = 50     # stories a year below which talk is "quiet" (the chips' rule too)


def yearly_stories(result: SearchResult) -> float:
    """Matched HN stories in the range's last 12 months (scaled up for shorter ranges)."""
    recent = result.months[-12:]
    return sum(m.hn_stories for m in recent) * 12 / len(recent) if recent else 0.0


def building_only(result: SearchResult) -> bool:
    """True when talk is too quiet to compare but building is solid, and GitHub has an index.

    Quiet means too thin to compare (thin_hn) and under QUIET_STORIES stories in the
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
    """One bar in "Who's building with it": a repo (url set) or everyone else (url None)."""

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
    """The "Who's building with it" caption: the range, and the shown repos' combined share
    (formatted as Takeaway 03 formats it)."""
    shown = [r for r in rows if r.url is not None]
    return WHO_CAPTION.format(start=month_label(result.start), end=month_label(result.end),
                              k=len(shown), n=f"{max(result.gh_range_repos, len(shown)):,}",
                              share=format_push_share(sum(r.share for r in shown)))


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
                   f'<span>{format_push_share(r.share)}</span></div></div>')
    return '<div class="bvb-who">' + "".join(out) + "</div>"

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



# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md): the tile beside
# the growth tiles. A column per start year in the range, the newest judged one as the number.
STUCK_LABEL = "Repos that stuck"
STUCK_SCALE = 0.6           # the columns' fixed top, so heights compare across topics
SHORT_YEARS = 7             # more columns than this: '16-style year labels


@dataclass(frozen=True)
class StuckColumn:
    """One start year: "ok" (share and typical set), "early" (too recent), or "few" repos."""

    year: int
    status: str
    share: float | None = None
    typical: float | None = None


@dataclass(frozen=True)
class StuckTile:
    """The tile's big number, its caption, and its columns (none when nothing can be judged)."""

    value: str
    caption: str
    columns: tuple[StuckColumn, ...]


def stuck_tile(result: SearchResult, typical: dict[int, float],
               last_judged: int | None = None) -> StuckTile:
    """The Repos that stuck tile for the range's start years (spec: "The tile")."""
    last_judged = last_judged_year(LAST_MONTH) if last_judged is None else last_judged
    cohorts = {c.year: c for c in result.cohorts}
    columns = []
    for year in stuck_years(result):
        cohort = cohorts.get(year)
        if year > last_judged:
            columns.append(StuckColumn(year, "early"))
        elif cohort is None or cohort.new_repos < MIN_NEW_REPOS:
            columns.append(StuckColumn(year, "few"))
        else:
            columns.append(StuckColumn(year, "ok", cohort.kept / cohort.new_repos,
                                       typical.get(year)))
    judged = [c for c in columns if c.status == "ok"]
    if not judged:
        if any(c.status == "few" for c in columns):
            return StuckTile(DASH, f"Too few new repos started in this range to judge "
                                   f"(under {MIN_NEW_REPOS} a year).", ())
        return StuckTile("Too early", "A repo can only be judged a full year after it starts. "
                                      "In this range, every start year is too recent.", ())
    newest = judged[-1]
    caption = f"of new repos started in {newest.year} were still active a year later."
    if newest.typical is not None:
        caption += f" Typical topic: {newest.typical:.0%}."
    return StuckTile(f"{newest.share:.0%}", caption, tuple(columns))


def stuck_legend_html(tile: StuckTile, topic: str) -> str:
    """The legend for the tile's top-right corner: the topic's color, then the typical line."""
    typical = any(c.typical is not None for c in tile.columns)
    return ('<div class="bvb-stuck-legend">'
            f'<span><i class="bvb-stuck-key"></i>{html.escape(topic)}</span>'
            + ('<span><i class="bvb-stuck-key bvb-stuck-key-typ"></i>Typical topic</span>'
               if typical else "") + "</div>")


def _stuck_column(column: StuckColumn, top: float, short: bool) -> str:
    """One year's column: its bar and typical mark, its year below, its hover text."""
    year = f"'{column.year % 100:02d}" if short else str(column.year)
    plot = ""
    if column.status == "ok":
        tip = f"{column.share:.0%} still active a year later"
        label = f"{column.year}: {tip}"
        plot = f'<div class="bvb-stuck-bar" style="height:{column.share / top * 100:.1f}%"></div>'
        if column.typical is not None:
            tip += f"<br>Typical topic: {column.typical:.0%}"
            label += f", typical topic {column.typical:.0%}"
            plot += (f'<div class="bvb-stuck-typ" '
                     f'style="bottom:{column.typical / top * 100:.1f}%"></div>')
    elif column.status == "early":
        tip = "Too early to judge"
        label = f"{column.year}: {tip}"
    else:
        tip = "Too few new repos to judge"
        label = f"{column.year}: {tip}"
        plot = f'<span class="bvb-stuck-none">{DASH}</span>'
    return (f'<div class="bvb-stuck-col" tabindex="0" role="listitem" '
            f'aria-label="{html.escape(label)}">'
            f'<div class="bvb-stuck-plot">{plot}</div>'
            f'<div class="bvb-stuck-year">{html.escape(year)}</div>'
            f'<div class="bvb-stuck-tip" aria-hidden="true">{tip}</div></div>')


def stuck_html(tile: StuckTile) -> str:
    """The tile's columns: no y-axis, a baseline, one "too early" label over recent years.

    Hover (or focus, so a tap works on phones) shows a column's share and the typical's.
    """
    if not tile.columns:
        return ""
    values = [v for c in tile.columns for v in (c.share, c.typical) if v is not None]
    top = max([STUCK_SCALE] + [v + 0.05 for v in values])
    short = len(tile.columns) > SHORT_YEARS
    judged = [_stuck_column(c, top, short) for c in tile.columns if c.status != "early"]
    early = [_stuck_column(c, top, short) for c in tile.columns if c.status == "early"]
    group = (f'<div class="bvb-stuck-early" style="flex:{len(early)}">{"".join(early)}'
             '<span class="bvb-stuck-early-label">too early</span></div>' if early else "")
    return ('<div class="bvb-stuck" role="list" aria-label="Share of new repos still active '
            f'a year later, by start year">{"".join(judged)}{group}</div>')


# The report structure (Dec 17, docs/specs/2026-12-17-report-structure-design.md): the
# topic page's contents rail, exhibit labels, and source lines.
class Section(NamedTuple):
    """One section of the topic page: its anchor (an HTML id), number, and rail label."""

    anchor: str
    number: str
    label: str


# Exhibit labels use the spec's longer name where the rail's would be too terse.
EXHIBIT_NAMES = {"bvb-ex-typical": "Against the typical topic"}
MARKET_TERMS = 87            # the typical topic's terms (pipeline.build_reference; tested)
GITHUB_ONLY = ("bvb-ex-stick", "bvb-ex-who", "bvb-ex-projects")


def sections(result: SearchResult, building: bool, *,
             vs_typical: bool = True) -> tuple[Section, ...]:
    """The page's sections in page order, numbered 00, 01, … over only those drawn.

    Takeaways (there is always a trend takeaway), Trend (its card holds the notes and
    the toggle even without a chart) and Method always show. Did it stick needs a judged
    start year, Who builds it matched repos, Projects GitHub data; vs. Typical never shows
    on a building-only page, nor when `vs_typical` is False (no typical-topic chart to draw).
    """
    drawn = [("bvb-takeaways", "Takeaways"), ("bvb-ex-trend", "Trend")]
    if stuck_tile(result, {}).columns:
        drawn.append(("bvb-ex-stick", "Did it stick"))
    if whos_building(result):
        drawn.append(("bvb-ex-who", "Who builds it"))
    if vs_typical and not building:
        drawn.append(("bvb-ex-typical", "vs. Typical"))
    if projects_rows(result) is not None:
        drawn.append(("bvb-ex-projects", "Projects"))
    drawn.append(("bvb-method", "Method"))
    return tuple(Section(anchor, f"{i:02d}", label) for i, (anchor, label) in enumerate(drawn))


def exhibit_pairs(contents: tuple[Section, ...]) -> tuple[tuple[Section, ...], ...]:
    """The exhibits after the trend, two to a row in drawn order (02 | 03, 04 | 05 by
    number), so a missing exhibit never leaves a half-empty row; a leftover last one
    sits alone."""
    after = [s for s in contents if s.anchor.startswith("bvb-ex-") and s.anchor != "bvb-ex-trend"]
    return tuple(tuple(after[i:i + 2]) for i in range(0, len(after), 2))


def rail_html(rows: tuple[Section, ...]) -> str:
    """The contents rail's links, one per section, each jumping to its anchor."""
    links = "".join(f'<a href="#{html.escape(s.anchor)}"><b>{html.escape(s.number)}</b>'
                    f"{html.escape(s.label)}</a>" for s in rows)
    return f'<nav class="bvb-rail" aria-label="Contents">{links}</nav>'


def exhibit_label_html(section: Section) -> str:
    """The small ruled label above a section ("EXHIBIT 01 · TREND"), carrying its anchor."""
    name = EXHIBIT_NAMES.get(section.anchor, section.label)
    prefix = "Exhibit " if section.anchor.startswith("bvb-ex-") else ""
    text = f"{prefix}{section.number} · {name}".upper()
    return f'<div class="bvb-exl" id="{html.escape(section.anchor)}">{html.escape(text)}</div>'


def source_line(result: SearchResult, exhibit: str, market_terms: int = MARKET_TERMS) -> str:
    """The muted line under an exhibit (spec "Source lines"). `exhibit` is its anchor.

    GitHub-only exhibits (and a building-only page's trend chart, which draws GitHub
    alone) drop the Hacker News part; the typical-topic chart names the typical topic.
    """
    hn = exhibit not in GITHUB_ONLY and not (exhibit == "bvb-ex-trend" and building_only(result))
    sources = (["Hacker News (Algolia)"] if hn else []) + ["GitHub pushes (GH Archive)"]
    sources.append(f"automated repos {'included' if result.include_automated else 'left out'}")
    if exhibit == "bvb-ex-typical":
        sources.append(f"typical topic: {market_terms} everyday tech terms")
    sources.append("Buzz vs. Build analysis")
    return "Source: " + " · ".join(sources)


# The report's words (Dec 17, Task 7): the takeaways box, Home's finding rows, callouts.

SIDE_CLASS = {"talk": "bvb-talk", "build": "bvb-build"}


def _badge(number: int) -> str:
    """A square mono number badge: '01'."""
    return f'<span class="bvb-no">{number:02d}</span>'


def _pieces(takeaway: Takeaway) -> str:
    """A takeaway's pieces, each escaped; talk and building pieces in their text colors."""
    return "".join(f'<span class="{SIDE_CLASS[side]}">{html.escape(text)}</span>' if side
                   else html.escape(text) for text, side in takeaway)


def takeaways_html(takeaways: tuple[Takeaway, ...]) -> str:
    """00 · Key takeaways: a ruled box with a header and numbered rows; "" when there are none."""
    if not takeaways:
        return ""
    rows = "".join(f'<div class="bvb-tk-row">{_badge(i)}<p>{_pieces(t)}</p></div>'
                   for i, t in enumerate(takeaways, 1))
    return ('<div class="bvb-tk"><div class="bvb-tk-hd"><span>KEY TAKEAWAYS</span>'
            f"<span>WRITTEN FROM THE NUMBERS BELOW</span></div>{rows}</div>")


def finding_html(finding: Finding, number: int) -> str:
    """One Home finding row: its badge, "{Topic}: {phrase}", 24 months of lines, and the
    Past-year changes in the tiles' format (so they match the topic page exactly)."""
    row = finding.row
    lines = sparkline_img(row.talk_series, row.build_series, 140, 30, row.label,
                          css_class="bvb-frow-spark")
    return (f'<div class="bvb-frow">{_badge(number)}'
            f'<span class="bvb-frow-text">{html.escape(row.label)}: {html.escape(finding.phrase)}</span>'
            f'{lines}<span class="bvb-frow-vals"><span class="bvb-talk">Talk {format_growth(row.talk)}'
            f'</span> · <span class="bvb-build">Build {format_growth(row.build)}</span></span></div>')


CALLOUT_COLORS = {HN: LIGHT["talk"], GH: LIGHT["build"]}   # the chart's line colors, both modes
CALLOUT_AX, CALLOUT_AY = 56, -28        # the label's offset from its point, in pixels


def callout_annotation(callout: Callout, first: date, last: date) -> dict:
    """A callout as Plotly annotation settings: an arrow from a small ruled label to the point.

    Border and arrow take the side's line color. The label's text has no color of its own,
    so it takes the chart's theme font color and reads in light and dark; app/style.py
    fills its box with the card color. The label sits toward the middle of the chart, so
    it never runs off either edge. Plotly reads HTML in the text, so it is escaped.
    """
    color = CALLOUT_COLORS[callout.side]
    middle = first + (last - first) / 2
    return {"x": callout.month, "y": callout.value, "text": html.escape(callout.text),
            "showarrow": True, "arrowhead": 0, "arrowwidth": 1, "arrowcolor": color,
            "ax": CALLOUT_AX if callout.month <= middle else -CALLOUT_AX, "ay": CALLOUT_AY,
            "bordercolor": color, "borderwidth": 1, "borderpad": 3, "bgcolor": LIGHT["card"],
            "font": {"family": PLOT_FONT, "size": 11}}
