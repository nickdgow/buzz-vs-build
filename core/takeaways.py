"""The report's takeaways, written by fixed rules from the numbers (no AI).

Spec: docs/specs/2026-12-17-report-structure-design.md ("Shared terms", "Takeaway
01/02/03", "Exhibit titles", "Callouts on the main chart"). A sentence must never overstate: a pattern ("… than for 9 in 10 everyday
tech topics") is named only when the data isn't thin, the side is beyond 9 in 10 of
the typical topic, and it stays so for ranges ending 1 and 2 months earlier.

Pure functions: no Streamlit, no database. A takeaway is a tuple of pieces, each
(text, side) with side None, "talk" or "build"; the page escapes every text and
colors the talk and building pieces.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from statistics import median

from core.momentum import beyond
from core.search import (COHORT_START, CONCENTRATION, MIN_NEW_REPOS, MIN_REPOS, MIN_STORIES,
                         MonthRow, SearchResult)
from core.verdict import (Reference, evidence_reasons, typical_building_growth, typical_changes,
                          typical_keep_shares, typical_ratio, typical_retention)

HN, GH = "Hacker News", "GitHub"
WHO_TOP = 6                  # repos named in "Who's building with it" (and "the top six")
STEADY = 5                   # a change under 5% either way "held about steady"
PATTERN_TAIL = "for 9 in 10 everyday tech topics"
RETENTION = {"bigger": "higher", "smaller": "lower"}   # Repo retention (Dec 20)
STABLE_ENDS = 3              # the end month and the two before it
SIDE_WORD = {"talk": "talk", "build": "building"}
NUMBER_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}
LEVEL = 0.10                 # lines ending within 10% of each other "end level" (Exhibit 01)
                             # and "moved about together" (Takeaway 01): one definition
LONG_LEAD = 6                # a lead of 6+ months is "stayed ahead … since"
MANY_CROSSINGS = 4           # 4+ crossings "keep trading the lead" (decisive ones only)
PEAK_MIN = 125               # a peak callout needs an index of at least 125 …
PEAK_OVER_LAST = 1.25        # … and at least 1.25× the side's last value
RECENT = 3                   # no peak callout in the last 3 months
MAX_CALLOUTS = 3
NEUTRAL_TITLE = "Hacker News talk vs. GitHub building"
BUILDING_TITLE = "GitHub building"           # the building-only chart's neutral title
STICK_NEUTRAL = "Repo retention, by start year"
WHO_NEUTRAL = "Who's building with it"
LINE_WORD = {HN: "talk", GH: "building"}

Piece = tuple[str, str | None]
Takeaway = tuple[Piece, ...]


@dataclass(frozen=True)
class SidePattern:
    """One side beyond 9 in 10 of the typical topic, stable over three end months."""

    side: str        # "talk" | "build"
    direction: str   # "high" | "low"
    change: float    # the side's change in share over the range (the tile's number)


def ahead_runs(talk: list[float], build: list[float]) -> list[tuple[int, int, str]]:
    """Runs of months where one line is above the other: (first, last, leader), leader HN or GH.

    The main chart shades each run in its leader's color (Dec 17). Each run after the
    first starts at the previous run's last month, so the shading has no gaps where the
    lines cross. A tie stays with the side that led before it; ties at the very start
    go to the first side that leads. Empty if a line is missing, the two differ in
    length, or they tie everywhere.
    """
    if not talk or len(talk) != len(build):
        return []
    leaders: list[str | None] = [HN if t > b else GH if b > t else None for t, b in zip(talk, build)]
    first = next((leader for leader in leaders if leader), None)
    if first is None:
        return []
    runs: list[tuple[int, int, str]] = []
    current, start = first, 0
    for i, leader in enumerate(leaders):
        if leader and leader != current:
            runs.append((start, i - 1, current))
            current, start = leader, i - 1
    runs.append((start, len(leaders) - 1, current))
    return runs


def decisive_crossings(talk: list[float], build: list[float]) -> int:
    """How often the lead changes, counting only months the lines are at least LEVEL apart.

    The owner's rule (Dec 18, "Ignore tiny crossings"): months where the lines sit within
    10% of each other (ends_level, the "end level" test) don't change who leads, so early
    jitter near 100 isn't "trading the lead". The chart's shading still follows every
    crossing (ahead_runs).
    """
    leader, count = None, 0
    for t, b in zip(talk, build):
        if ends_level(t, b):
            continue
        now = HN if t > b else GH
        if leader and now != leader:
            count += 1
        leader = now
    return count


def stuck_years(result: SearchResult) -> list[int]:
    """The start years in the range, from 2016, leaving out a final year the data only
    partly covers (2026 in data through May)."""
    last = result.end.year if result.end.month == 12 else result.end.year - 1
    return list(range(max(result.start.year, COHORT_START.year), last + 1))


# Number formats ----------------------------------------------------------------------

def _month(month: date) -> str:
    """A month as 'May 2021'."""
    return month.strftime("%b %Y")


def _percent(change: float) -> int:
    """A change as a whole percent, unsigned (−0.386 → 39)."""
    return abs(round(change * 100))


def format_growth(growth: float | None) -> str:
    """A growth fraction as a signed whole percent (0.42 → '+42%'); '—' if None.

    The tiles use it too (app/view.py imports it), so a takeaway's number matches its tile.
    """
    if growth is None:
        return "—"
    percent = round(growth * 100)
    if percent == 0:
        return "0%"
    return f"{'+' if percent > 0 else '−'}{abs(percent):,}%"


def format_push_share(share: float) -> str:
    """A share of matched pushes: whole percents from 10%, one decimal below ('1.6%', '7%'),
    two significant digits under 1% ('0.41%').

    Takeaway 03 and Exhibit 03 (app/view.py: the caption and the bar labels) all use it,
    so every share printed about who builds it is identical.
    """
    percent = float(f"{share * 100:.2g}") if share < 0.1 else round(share * 100)
    if percent >= 10 or percent == 0:
        return f"{percent:.0f}%"
    if percent >= 1:
        return f"{percent:.1f}".removesuffix(".0") + "%"
    return f"{percent:.{1 - math.floor(math.log10(percent))}f}%"


# The per-side pattern (shared with Home) ---------------------------------------------

def _avg(row: MonthRow, side: str) -> float:
    """A month's 3-month average share on one side (the search already followed the
    automated toggle for GitHub)."""
    return row.hn_avg if side == "talk" else row.gh_avg


def _enough(months: tuple[MonthRow, ...], i: int, side: str) -> bool:
    """True when the 3-month window ending at months[i] has enough matches to measure:
    MIN_STORIES stories for talk, MIN_REPOS repos for building (the thin rules)."""
    if i < 2:
        return False
    if side == "talk":
        return sum(r.hn_stories for r in months[i - 2:i + 1]) >= MIN_STORIES
    return months[i].gh_repos >= MIN_REPOS


def _stable_direction(result: SearchResult, reference: Reference | None,
                      side: str) -> str | None:
    """"high" or "low" when the side is beyond 9 in 10 of the typical topic at the end
    month and at the two ends before it (same start), else None.

    The earlier ends must also have enough matches in their end windows; where an
    earlier comparison can't be made, there is no pattern.
    """
    months = result.months
    if reference is None or len(months) < STABLE_ENDS or _avg(months[0], side) <= 0:
        return None
    directions = set()
    for i in range(len(months) - STABLE_ENDS, len(months)):
        if i < len(months) - 1 and not _enough(months, i, side):
            return None
        change = _avg(months[i], side) / _avg(months[0], side) - 1
        talk, build = typical_changes(result, reference, months[i].month)
        directions.add(beyond(change, talk if side == "talk" else build))
    return directions.pop() if len(directions) == 1 else None


def _growth(result: SearchResult, side: str) -> float | None:
    """The side's change over the range, as its tile shows it."""
    return result.hn_growth if side == "talk" else result.gh_growth


def patterns_allowed(result: SearchResult, building: bool = False) -> bool:
    """The one thin-data gate for every pattern (trend and stick, topic page and Home).

    Two-line pages: no evidence_reasons at all. Building-only pages are rated on
    building alone: no thin_repos, no concentrated, and a GitHub index at the start.
    """
    reasons = set(evidence_reasons(result))
    if not building:
        return bool(result.months) and not reasons
    return (bool(result.months) and result.months[0].gh_index is not None
            and not {"thin_repos", "concentrated"} & reasons)


def side_patterns(result: SearchResult, reference: Reference | None,
                  building: bool = False) -> tuple[SidePattern, ...]:
    """The sides whose change is beyond 9 in 10 of the typical topic, stably, on solid data.

    Gated by patterns_allowed; on building-only pages (`building`) only building is
    considered. Home uses this exact test with the same flag, so a Home finding is
    always repeated on its topic page.
    """
    if not patterns_allowed(result, building):
        return ()
    patterns = []
    for side in ("build",) if building else ("talk", "build"):
        growth = _growth(result, side)
        if growth is None:
            continue
        direction = _stable_direction(result, reference, side)
        if direction is not None:
            patterns.append(SidePattern(side, direction, growth))
    return tuple(patterns)


def _verb(pattern: SidePattern) -> str:
    """The verb follows the sign: a side can beat 9 in 10 topics while its share fell.

    The sign is the whole percent the sentence shows, so a change shown as 0% never
    "grew" or "fell".
    """
    percent = round(pattern.change * 100)
    if pattern.direction == "high":
        return "grew faster than" if percent > 0 else "held up better than"
    return "fell further than" if percent < 0 else "grew less than"


def _clauses(patterns: tuple[SidePattern, ...]) -> list[str]:
    """Lowercase pattern clauses: one shared clause when both sides take the same verb,
    else one per side, building first."""
    ordered = sorted(patterns, key=lambda p: p.side != "build")
    verbs = {_verb(p) for p in ordered}
    if len(ordered) == 2 and len(verbs) == 1:
        return [f"talk and building both {verbs.pop()} {PATTERN_TAIL}"]
    return [f"{SIDE_WORD[p.side]} {_verb(p)} {PATTERN_TAIL}" for p in ordered]


def pattern_phrase(patterns: tuple[SidePattern, ...]) -> str:
    """The patterns as one lowercase phrase (Home's findings use it verbatim).

    Two clauses are joined by "; ", building first. Empty without patterns.
    """
    return "; ".join(_clauses(patterns))


def _pattern_sentences(patterns: tuple[SidePattern, ...]) -> Takeaway:
    """The patterns as sentences, each after a space: "Building grew faster than …"."""
    return tuple((f" {clause[0].upper()}{clause[1:]}.", None) for clause in _clauses(patterns))


# Takeaway 01: the trend --------------------------------------------------------------

MISSING_INDEX = ("No talk or no building at the start of this range, so the two can't be "
                 "compared. Try a later start.")


def _side_text(result: SearchResult, side: str, thin: bool) -> Takeaway:
    """One side's clause: counts when thin, "held about steady" under 5%, else rose/fell."""
    word = SIDE_WORD[side]
    if thin:
        start, end, unit = ((result.hn_start_stories, result.hn_end_stories, "stories")
                            if side == "talk"
                            else (result.gh_start_repos, result.gh_end_repos, "repos"))
        return ((f"{word} went from ", None), (f"{start:,}", side), (" to ", None),
                (f"{end:,}", side), (f" {unit} a quarter, too few to measure its change", None))
    change = _growth(result, side)
    subject = f"{word}'s share of {HN if side == 'talk' else GH}"
    if _percent(change) < STEADY:
        return ((f"{subject} held about steady (", None), (format_growth(change), side), (")", None))
    verb = "rose" if change > 0 else "fell"
    return ((f"{subject} {verb} ", None), (f"{_percent(change):,}%", side))


def ends_level(talk: float, build: float) -> bool:
    """True when two values end within LEVEL of each other (|talk − building| ÷ the larger).

    The one definition behind Exhibit 01's "end level" title and Takeaway 01's "the two
    moved about together", so the title and the takeaway never disagree at the edge.
    """
    larger = max(talk, build)
    return larger <= 0 or abs(talk - build) / larger < LEVEL      # two zeros tie: level


def _ratio_words(ratio: float, level: bool) -> str:
    """Talk ÷ building in words: "the two moved about together" (when `level`) or "building
    did 1.3× better than talk". Described, never ranked."""
    if level:
        return "the two moved about together"
    if ratio > 1:
        return f"talk did {ratio:.1f}× better than building"
    return f"building did {1 / ratio:.1f}× better than talk"


def _comparison(result: SearchResult, reference: Reference | None) -> Takeaway:
    """", so building did 1.3× better than talk (typical topic: talk did 1.5× better)."""
    ratio = result.signal_to_code_now
    if not ratio or ratio <= 0:
        return ((".", None),)
    last = result.months[-1] if result.months else None
    if last is not None and last.hn_index is not None and last.gh_index is not None:
        level = ends_level(last.hn_index, last.gh_index)     # the title's own test
    else:
        level = ends_level(ratio, 1.0)
    words = _ratio_words(ratio, level)
    if words.startswith("the two"):
        return ((f", so {words}.", None),)
    typical = typical_ratio(result, reference)
    pieces: list[Piece] = [(f", so {words}", None)]
    if typical is not None and typical > 0:
        typical_words = _ratio_words(typical, ends_level(typical, 1.0))
        if not typical_words.startswith("the two"):
            typical_words = typical_words.rsplit(" than ", 1)[0]
        pieces.append((f" (typical topic: {typical_words})", None))
    pieces.append((".", None))
    return tuple(pieces)


def _two_line_trend(result: SearchResult, reference: Reference | None) -> Takeaway:
    """The trend for a topic with both lines (spec: "Two-line topics")."""
    reasons = set(evidence_reasons(result))
    if ("missing_index" in reasons or not result.months
            or result.hn_growth is None or result.gh_growth is None):
        return ((MISSING_INDEX, None),)
    talk_thin, build_thin = "thin_hn" in reasons, "thin_repos" in reasons
    pieces: list[Piece] = [(f"Since {_month(result.start)}, ", None),
                           *_side_text(result, "talk", talk_thin), (" and ", None),
                           *_side_text(result, "build", build_thin)]
    if talk_thin or build_thin:
        pieces.append((".", None))
    else:
        pieces.extend(_comparison(result, reference))
    pieces.extend(_pattern_sentences(side_patterns(result, reference)))
    return tuple(pieces)


def _building_only_trend(result: SearchResult, reference: Reference | None) -> Takeaway:
    """The trend for a building-only topic (spec: "Building-only topics")."""
    change = result.gh_growth
    stories = sum(r.hn_stories for r in result.months)
    since = f" since {_month(result.start)}"
    if change is None:
        pieces: list[Piece] = [("No GitHub building at the start of this range.", None)]
    else:
        if _percent(change) == 0:
            pieces = [("Building's share of GitHub pushes has held steady", None)]
        else:
            verb = "grew" if change > 0 else "fell"
            pieces = [(f"Building's share of GitHub pushes {verb} ", None),
                      (f"{_percent(change):,}%", "build")]
        pieces.append((since, None))
        typical = typical_building_growth(result, reference)
        if typical is not None:
            pieces.append((f" (typical topic: {format_growth(typical)})", None))
        pieces.append((".", None))
    pieces.append((f" Hacker News talk is too thin to compare ({stories:,} "
                   f"{'story' if stories == 1 else 'stories'} in this range).", None))
    pieces.extend(_pattern_sentences(side_patterns(result, reference, building=True)))
    return tuple(pieces)


def trend_takeaway(result: SearchResult, reference: Reference | None,
                   building: bool) -> Takeaway:
    """Takeaway 01: how each side's share moved, the talk-vs-building comparison, and any
    stable pattern. `building` is True on building-only pages."""
    if building:
        return _building_only_trend(result, reference)
    return _two_line_trend(result, reference)


# Takeaway 02: did it stick -----------------------------------------------------------

@dataclass(frozen=True)
class _Stick:
    """The newest judged start year's numbers behind Takeaway 02 and Exhibit 02's title."""

    year: int
    share: float             # kept ÷ new repos
    typical: float | None    # the typical topic's share that year
    size: str | None         # "bigger" | "smaller" when the pattern fires, else None


def _stick(result: SearchResult, reference: Reference | None, last_judged: int,
           building: bool) -> _Stick | None:
    """The stick numbers and pattern (see stick_takeaway); None without a judged year."""
    cohorts = {c.year: c for c in result.cohorts}
    years = [year for year in stuck_years(result)
             if year <= last_judged and year in cohorts
             and cohorts[year].new_repos >= MIN_NEW_REPOS]
    if not years:
        return None
    cohort = cohorts[years[-1]]
    share = cohort.kept / cohort.new_repos
    typical = typical_retention(result, reference).get(cohort.year)
    others = typical_keep_shares(result, reference, cohort.year)
    direction = beyond(share, others)
    error = math.sqrt(share * (1 - share) / cohort.new_repos)
    size = None
    if (direction is not None and patterns_allowed(result, building)
            and abs(share - median(others)) >= 2 * error):
        size = "bigger" if direction == "high" else "smaller"
    return _Stick(cohort.year, share, typical, size)


def stick_takeaway(result: SearchResult, reference: Reference | None,
                   last_judged: int, *, building: bool = False) -> Takeaway | None:
    """Takeaway 02: the newest judged start year's share of repos still active a year later.

    The year is the one the Repos that stuck tile reports (in the range, judged, with
    MIN_NEW_REPOS new repos). A pattern needs the share beyond 9 in 10 of the typical
    topic's and at least 2 standard errors (√(p(1−p)/n)) from its median; cohorts don't
    move with the end month, so there's no stability check. The pattern passes the same
    thin-data gate as the trend (patterns_allowed, with the page's `building` flag).
    None without a judged year.
    """
    stick = _stick(result, reference, last_judged, building)
    if stick is None:
        return None
    pieces: list[Piece] = [
        (f"{stick.share:.0%}", "build"),
        (f" of the repos started in {stick.year} were still active a year later", None)]
    if stick.typical is not None:
        pieces.append((f" (typical topic: {stick.typical:.0%})", None))
    pieces.append((".", None))
    if stick.size:
        pieces.append((f" Retention was {RETENTION[stick.size]} than {PATTERN_TAIL}.", None))
    return tuple(pieces)


# Takeaway 03: who builds it ----------------------------------------------------------

def _one_repo(result: SearchResult) -> bool:
    """True when matched repos exist and the top one holds more than CONCENTRATION of pushes."""
    share = result.top_repo_share
    return (bool(result.top_repos) and sum(r.gh_pushes for r in result.months) > 0
            and share is not None and share > CONCENTRATION)


def who_takeaway(result: SearchResult) -> Takeaway | None:
    """Takeaway 03: how concentrated the building is. Described, never ranked.

    One repo above CONCENTRATION gets the one-project warning; otherwise the biggest
    repo's and the top six's shares of matched pushes, as in "Who's building with it".
    None without matched repos.
    """
    total = sum(r.gh_pushes for r in result.months)
    if not result.top_repos or total <= 0:
        return None
    top = result.top_repos[0]
    if _one_repo(result):
        return ((f"One repo, {top.name}, holds ", None),
                (format_push_share(top.pushes / total), "build"),
                (" of matched pushes, so this trend may reflect one project.", None))
    shown = result.top_repos[:WHO_TOP]
    repos = max(result.gh_range_repos, len(shown))
    pieces: list[Piece] = [("The biggest repo holds ", None), (format_push_share(top.pushes / total), "build"),
                           (" of matched pushes", None)]
    if len(shown) > 1:
        pieces += [(f" and the top {NUMBER_WORDS[len(shown)]} ", None),
                   (format_push_share(sum(r.pushes for r in shown) / total), "build")]
    pieces += [(", across ", None), (f"{repos:,}", "build"),
               (f" {'repo' if repos == 1 else 'repos'}.", None)]
    return tuple(pieces)



# Exhibit titles ----------------------------------------------------------------------

def _lines(result: SearchResult) -> tuple[list[float], list[float]]:
    """The main chart's two lines: talk and building indexes, month by month."""
    return ([r.hn_index for r in result.months], [r.gh_index for r in result.months])


def _level(talk: float, build: float) -> str | None:
    """Rule 3: the "end level" title when the lines end within LEVEL of each other.

    "both up/down about N%" uses the two ends' average; "both near where they started"
    when that rounds under STEADY; no "both" clause when one side rose and the other
    fell, since "both" would then overstate one of them.
    """
    if not ends_level(talk, build):
        return None
    title = "Talk and building end level"
    average = (talk + build) / 2 - 100
    if abs(round(average)) < STEADY:
        return f"{title}, both near where they started"
    if (talk - 100) * (build - 100) <= 0:
        return title
    return f"{title}, both {'up' if average > 0 else 'down'} about {abs(round(average))}%"


def _two_line_title(result: SearchResult) -> tuple[str, tuple[int, str] | None]:
    """Exhibit 01's title on a two-line page (rules 2–7), and where the current lead began
    (month index, leader) when the title is rule 5, for the lead-change callout."""
    if not patterns_allowed(result):                         # rule 2: thin or no index
        return NEUTRAL_TITLE, None
    talk, build = _lines(result)
    level = _level(talk[-1], build[-1])                      # rule 3
    if level:
        return level, None
    runs = ahead_runs(talk, build)
    first, last, leader = runs[-1]
    ahead, behind = LINE_WORD[leader], LINE_WORD[GH if leader == HN else HN]
    if len(runs) == 1:                                       # rule 4
        return f"{ahead.capitalize()} has stayed ahead of {behind} the whole time", None
    began = first + 1                                        # the first month after the crossing
    month = _month(result.months[began].month)
    if last - first >= LONG_LEAD:                            # rule 5
        return f"{ahead.capitalize()} has stayed ahead of {behind} since {month}", (began, leader)
    if decisive_crossings(talk, build) >= MANY_CROSSINGS:    # rule 6
        return "Talk and building keep trading the lead", None
    return f"{ahead.capitalize()} moved ahead of {behind} in {month}", None   # rule 7


def trend_title(result: SearchResult, building: bool) -> str:
    """Exhibit 01's title, stating the finding by the spec's rules 1–7, in order.

    "Ahead" means the higher index, as in the chart's shading; leads and crossings
    come from ahead_runs. Building-only pages (rule 1) state building's change; where
    building is thin or missing there, the building-only chart's neutral title.
    """
    if building:
        change = result.gh_growth
        if change is None or not patterns_allowed(result, True):
            return BUILDING_TITLE
        verb = ("held steady" if _percent(change) == 0
                else f"{'grew' if change > 0 else 'fell'} {_percent(change):,}%")
        return f"Building {verb} since {_month(result.start)}"
    return _two_line_title(result)[0]


def stick_title(result: SearchResult, reference: Reference | None, last_judged: int,
                *, building: bool = False) -> str:
    """Exhibit 02's title: Takeaway 02's pattern when it fires, else the neutral title.

    Same inputs and gate as stick_takeaway, so the two never disagree.
    """
    stick = _stick(result, reference, last_judged, building)
    if stick is None or stick.size is None:
        return STICK_NEUTRAL
    return f"{RETENTION[stick.size].capitalize()} repo retention than {PATTERN_TAIL}"


def who_title(result: SearchResult) -> str:
    """Exhibit 03's title: the one-repo warning when concentrated, else the neutral title."""
    return "One repo does most of the building" if _one_repo(result) else WHO_NEUTRAL


# Callouts on the main chart ----------------------------------------------------------

@dataclass(frozen=True)
class Callout:
    """A labeled point on the main chart: a side's peak or where the current lead began."""

    month: date
    side: str        # HN or GH
    value: float     # the side's index that month (where the label points)
    text: str


def _chart_drawn(result: SearchResult, building: bool) -> bool:
    """True when the main chart is drawn: both indexes at the start, or building's alone
    on a building-only page."""
    if not result.months or result.months[0].gh_index is None:
        return False
    return building or result.months[0].hn_index is not None


def _peak(result: SearchResult, side: str) -> Callout | None:
    """The side's peak callout, or None unless it's a real peak on solid data.

    The highest index (its first month) must be before the last RECENT months, at
    least PEAK_MIN and PEAK_OVER_LAST × the last value, with enough matches in its
    own 3-month window. The caller checks the side isn't thin.
    """
    months = result.months
    values = [r.hn_index if side == "talk" else r.gh_index for r in months]
    i = max(range(len(values)), key=lambda k: (values[k], -k))
    peak = values[i]
    if (i >= len(values) - RECENT or peak < PEAK_MIN or peak < PEAK_OVER_LAST * values[-1]
            or not _enough(months, i, side)):
        return None
    label = "Talk" if side == "talk" else "Building"
    return Callout(months[i].month, HN if side == "talk" else GH, float(peak),
                   f"{label} peak · {_month(months[i].month)} · {round(peak):,}")


def callouts(result: SearchResult, building: bool) -> tuple[Callout, ...]:
    """At most three callouts: each side's real peak, then where the current lead began.

    No peak on a thin side (talk: thin_hn; building: thin_repos or concentrated). The
    lead-change mark appears only with Exhibit 01's rule-5 title. Building-only pages
    get building's peak alone; no callouts when the chart isn't drawn.
    """
    if not _chart_drawn(result, building):
        return ()
    reasons = set(evidence_reasons(result))
    sides = [] if building or "thin_hn" in reasons else ["talk"]
    if not {"thin_repos", "concentrated"} & reasons:
        sides.append("build")
    found = [peak for side in sides if (peak := _peak(result, side)) is not None]
    if not building:
        lead = _two_line_title(result)[1]
        if lead is not None:
            began, leader = lead
            row = result.months[began]
            found.append(Callout(row.month, leader,
                                 float(row.hn_index if leader == HN else row.gh_index),
                                 f"{LINE_WORD[leader].capitalize()} ahead from "
                                 f"{_month(row.month)}"))
    return tuple(found[:MAX_CALLOUTS])


# The report --------------------------------------------------------------------------

@dataclass(frozen=True)
class Report:
    """Everything the topic page writes from the numbers."""

    takeaways: tuple[Takeaway, ...]      # 0–3, in order: trend, stick, who
    trend_title: str                     # Exhibit 01's title
    stick_title: str                     # Exhibit 02's title
    who_title: str                       # Exhibit 03's title
    callouts: tuple[Callout, ...]        # 0–3, on the main chart


def report(result: SearchResult, reference: Reference | None, building: bool,
           last_judged: int) -> Report:
    """The topic page's report: takeaways, exhibit titles and callouts.

    `building` is True on building-only pages and is passed to every rule that
    depends on it, so titles and takeaways always agree.
    """
    takeaways = (trend_takeaway(result, reference, building),
                 stick_takeaway(result, reference, last_judged, building=building),
                 who_takeaway(result))
    return Report(
        takeaways=tuple(t for t in takeaways if t is not None),
        trend_title=trend_title(result, building),
        stick_title=stick_title(result, reference, last_judged, building=building),
        who_title=who_title(result),
        callouts=callouts(result, building))
