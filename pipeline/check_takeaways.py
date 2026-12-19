"""Check, on the real local data, that no takeaway, title or callout overstates.

Runs every category topic at Past year and Past 5 years through search() and
core.takeaways.report(), the way the topic page does, and re-tests each sentence
against the spec's rules (docs/specs/2026-12-17-report-structure-design.md, "Shared
terms" through "Callouts on the main chart"): no pattern on thin data, never more
than "9 in 10", takeaway 01's numbers equal to the tiles', titles that match the
lines, callouts only where the spec allows them. It also checks Home's findings
against the Past-year pages they link to.

Local only (pytest has no data). Reads data/, never writes it. A few minutes.

Usage:
    python -m pipeline.check_takeaways [--printout PATH]

Prints each problem (topic, range, rule, text) and a last line "N problems";
exits 1 when N > 0. --printout writes every page's titles, takeaways and callouts.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import median

from app.view import (building_only, format_growth, format_ratio, preset_range, stuck_tile,
                      who_caption, whos_building, whos_building_html)
from core.browse import home_findings, load_browse
from core.search import (DATA_DIR, FIRST_MONTH, LAST_MONTH, MIN_NEW_REPOS, SearchResult,
                         last_judged_year, open_data, search)
from core.takeaways import (GH, HN, NEUTRAL_TITLE, BUILDING_TITLE, Report, patterns_allowed,
                            report, side_patterns)
from core.verdict import (MIN_MARKET_TERMS, evidence_reasons, load_reference,
                          typical_building_growth, typical_changes, typical_keep_shares,
                          typical_ratio, typical_retention)
from pipeline.categories import CATEGORIES

PRESETS = ("Past year", "Past 5 years")
PATTERN = "9 in 10"
RECENT = 3                    # no callout in the range's last 3 months
LONG_LEAD = 6                 # a "since" lead lasts at least 6 months
LEVEL = 0.10                  # "end level" lines end within 10% of each other
MANY_CROSSINGS = 4            # "keep trading the lead" needs 4+ decisive crossings
PEAK_MIN, PEAK_OVER_LAST = 125, 1.25
MONTHS = {m: i for i, m in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
SIDE = {"talk": "talk", "building": "build"}
VERBS = {"grew faster than": ("high", "pos"), "held up better than": ("high", "nonpos"),
         "fell further than": ("low", "neg"), "grew less than": ("low", "nonneg")}


@dataclass
class Page:
    """One topic page as the check sees it."""

    topic: str
    preset: str
    result: SearchResult
    building: bool
    written: Report
    problems: list[str] = field(default_factory=list)

    def flag(self, rule: str, text: str) -> None:
        """Record a problem with the rule it breaks and the offending text."""
        self.problems.append(f"{self.topic} · {self.preset} · {rule}: {text}")


def plain(takeaway) -> str:
    """A takeaway's pieces as one plain string."""
    return "".join(text for text, _ in takeaway)


def parse_month(text: str) -> date:
    """'Feb 2022' → date(2022, 2, 1)."""
    name, year = text.split()
    return date(int(year), MONTHS[name], 1)


def sign_ok(rule: str, percent: int) -> bool:
    """Whether a shown whole percent fits a verb's sign rule."""
    return {"pos": percent > 0, "nonpos": percent <= 0, "neg": percent < 0,
            "nonneg": percent >= 0}[rule]


def direction(value: float, others: list[float]) -> str | None:
    """Beyond 9 in 10, recounted here: high when 90% are strictly below, low when 90% above."""
    if len(others) < MIN_MARKET_TERMS:
        return None
    if sum(o < value for o in others) * 10 >= 9 * len(others):
        return "high"
    if sum(o > value for o in others) * 10 >= 9 * len(others):
        return "low"
    return None


def stable_direction(result: SearchResult, reference, side: str) -> str | None:
    """The side's direction at the end month and the two before it, recounted, or None."""
    avgs = [r.hn_avg if side == "talk" else r.gh_avg for r in result.months]
    if len(avgs) < 3 or avgs[0] <= 0:
        return None
    found = set()
    for i in range(len(avgs) - 3, len(avgs)):
        talk, build = typical_changes(result, reference, result.months[i].month)
        found.add(direction(avgs[i] / avgs[0] - 1, talk if side == "talk" else build))
    return found.pop() if len(found) == 1 else None


# The rules ---------------------------------------------------------------------------

def check_overstatement(page: Page, texts: list[str]) -> None:
    """No pattern on thin data, never more than "9 in 10", and every "everyday tech
    topics" is "9 in 10 everyday tech topics"."""
    allowed = patterns_allowed(page.result, page.building)
    for text in texts:
        if PATTERN in text and not allowed:
            page.flag("'9 in 10' on thin data", text)
        for a, b in re.findall(r"(\d+)\s+(?:in|out of)\s+(\d+)", text):
            if int(b) and int(a) / int(b) > 0.9:
                page.flag("number above 9 in 10", text)
        if re.search(r"\d+(?:\.\d+)?%\s+of\s+(?:the\s+)?(?:everyday|typical|tech|all)\b.*topics",
                     text):
            page.flag("percent of topics", text)
        if text.count("everyday tech topics") != text.count(f"{PATTERN} everyday tech topics"):
            page.flag("topics count other than 9 in 10", text)


def check_patterns(page: Page, reference, trend: str) -> None:
    """Each named trend pattern is recounted: beyond 9 in 10 at three ends, verb by sign."""
    result = page.result
    for match in re.finditer(r"(Talk and building both|Talk|Building) ([a-z ]+? than) for 9 in 10",
                             trend):
        who, verb = match.groups()
        sides = ["talk", "build"] if who.startswith("Talk and") else [SIDE[who.lower()]]
        if verb not in VERBS:
            page.flag("unknown pattern verb", match.group(0))
            continue
        want, sign = VERBS[verb]
        for side in sides:
            growth = result.hn_growth if side == "talk" else result.gh_growth
            if growth is None or not sign_ok(sign, round(growth * 100)):
                page.flag(f"pattern verb against {side}'s sign ({format_growth(growth)})",
                          match.group(0))
            if stable_direction(result, reference, side) != want:
                page.flag(f"pattern not recounted as stable {want} for {side}", match.group(0))
    if PATTERN in trend and not re.search(r"(Talk|Building)[a-z ]+? than for 9 in 10", trend):
        page.flag("unparsed pattern", trend)


def check_stick(page: Page, reference, stick: str | None) -> None:
    """Takeaway 02 equals the Repos that stuck tile; its pattern is recounted."""
    if stick is None:
        return
    tile = stuck_tile(page.result, typical_retention(page.result, reference))
    share = re.match(r"(\d+)% of the repos started in (\d{4})", stick)
    if share is None or f"{share.group(1)}%" != tile.value or share.group(2) not in tile.caption:
        page.flag(f"stick differs from tile ({tile.value}, {tile.caption})", stick)
        return
    typical = re.search(r"\(typical topic: (\d+%)\)", stick)
    if typical and f"Typical topic: {typical.group(1)}." not in tile.caption:
        page.flag("stick's typical differs from tile", stick)
    size = re.search(r"A (bigger|smaller) share stuck than for 9 in 10", stick)
    if PATTERN in stick and size is None:
        page.flag("unparsed stick pattern", stick)
    if size:
        year = int(share.group(2))
        cohort = next(c for c in page.result.cohorts if c.year == year)
        p = cohort.kept / cohort.new_repos
        others = typical_keep_shares(page.result, reference, year)
        want = "high" if size.group(1) == "bigger" else "low"
        error = (p * (1 - p) / cohort.new_repos) ** 0.5
        if (cohort.new_repos < MIN_NEW_REPOS or direction(p, others) != want
                or abs(p - median(others)) < 2 * error):
            page.flag("stick pattern not recounted", stick)


def check_trend_numbers(page: Page, reference, trend: str) -> None:
    """Takeaway 01's numbers equal the tiles'; no percent or ratio on a thin side."""
    result, reasons = page.result, set(evidence_reasons(page.result))
    talk_thin, build_thin = "thin_hn" in reasons, "thin_repos" in reasons
    if page.building:
        if build_thin and "%" in trend.split(" Hacker News talk")[0]:
            page.flag("percent on thin building", trend)
        match = re.search(r"Building's share of GitHub pushes (grew|fell) ([\d,]+)%", trend)
        if match:
            shown = ("+" if match.group(1) == "grew" else "−") + match.group(2) + "%"
            if shown != format_growth(result.gh_growth):
                page.flag(f"building percent differs from tile {format_growth(result.gh_growth)}",
                          trend)
        elif "held steady" in trend and format_growth(result.gh_growth) != "0%":
            page.flag("'held steady' but tile not 0%", trend)
        typical = re.search(r"\(typical topic: ([^)]+)\)", trend)
        if typical and typical.group(1) != format_growth(typical_building_growth(result, reference)):
            page.flag("typical growth differs from tile caption", trend)
        return
    for side, subject, thin, growth, counts in (
            ("talk", "talk's share of Hacker News", talk_thin, result.hn_growth,
             (result.hn_start_stories, result.hn_end_stories)),
            ("building", "building's share of GitHub", build_thin, result.gh_growth,
             (result.gh_start_repos, result.gh_end_repos))):
        moved = re.search(rf"{subject} (rose|fell) ([\d,]+)%", trend)
        steady = re.search(rf"{subject} held about steady \(([^)]+)\)", trend)
        if thin and (moved or steady):
            page.flag(f"percent on thin {side}", trend)
        if moved:
            shown = ("+" if moved.group(1) == "rose" else "−") + moved.group(2) + "%"
            if shown != format_growth(growth):
                page.flag(f"{side} percent differs from tile {format_growth(growth)}", trend)
        if steady and steady.group(1) != format_growth(growth):
            page.flag(f"{side} steady percent differs from tile {format_growth(growth)}", trend)
        went = re.search(rf"{side} went from ([\d,]+) to ([\d,]+)", trend)
        if went and (went.group(1), went.group(2)) != tuple(f"{n:,}" for n in counts):
            page.flag(f"{side} counts differ from tile {counts}", trend)
    if (talk_thin or build_thin) and "×" in trend:
        page.flag("ratio on a thin side", trend)
    ratio = result.signal_to_code_now
    times = re.search(r"so (talk|building) did ([\d.]+)× better than", trend)
    if times:
        # The tile shows the ratio to 2 decimals (1.35×) and the takeaway to 1 (1.3×), both
        # rounded from the same number, so compare with that number, not the tile's text.
        value = ratio if times.group(1) == "talk" else 1 / ratio
        if f"{value:.1f}" != times.group(2) or (times.group(1) == "talk") != (ratio > 1):
            page.flag(f"ratio differs from tile {format_ratio(ratio)}", trend)
    # "Moved about together" is Exhibit 01's "end level" test (one definition, Dec 18).
    last = result.months[-1] if result.months else None
    if last and last.hn_index is not None and last.gh_index is not None:
        level = abs(last.hn_index - last.gh_index) / max(last.hn_index, last.gh_index) < LEVEL
        if "moved about together" in trend and not level:
            page.flag(f"'together' but ratio {format_ratio(ratio)}", trend)
        if times and level:
            page.flag(f"lines end level but ratio {format_ratio(ratio)} named", trend)
    typical = re.search(r"\(typical topic: (talk|building) did ([\d.]+)× better\)", trend)
    if typical:
        t = typical_ratio(result, reference)
        value = t if typical.group(1) == "talk" else 1 / t
        if f"{value:.1f}" != typical.group(2):
            page.flag("typical ratio differs", trend)


def lines(result: SearchResult) -> tuple[list[float], list[float]]:
    """The main chart's talk and building indexes."""
    return [r.hn_index for r in result.months], [r.gh_index for r in result.months]


def crossings(talk: list[float], build: list[float]) -> int:
    """How often the leader changes, counting only months the lines are at least LEVEL
    apart (the owner's "ignore tiny crossings", Dec 18); closer months keep the leader."""
    leader, count = None, 0
    for t, b in zip(talk, build):
        larger = max(t, b)
        close = larger <= 0 or abs(t - b) / larger < LEVEL
        now = leader if close else "talk" if t > b else "build"
        if leader and now != leader:
            count += 1
        leader = now
    return count


def check_title(page: Page, title: str) -> None:
    """Exhibit 01's title matches the lines (rules 1–7), and is neutral on thin data."""
    result = page.result
    if page.building:
        moved = re.match(r"Building (grew|fell) ([\d,]+)% since", title)
        if not patterns_allowed(result, True) and title != BUILDING_TITLE:
            page.flag("building-only title on thin data", title)
        if moved:
            shown = ("+" if moved.group(1) == "grew" else "−") + moved.group(2) + "%"
            if shown != format_growth(result.gh_growth):
                page.flag("title percent differs from tile", title)
        return
    if not patterns_allowed(result):
        if title != NEUTRAL_TITLE:
            page.flag("title not neutral on thin data", title)
        return
    talk, build = lines(result)
    index = {r.month: i for i, r in enumerate(result.months)}
    series = {"Talk": talk, "Building": build}
    if title.startswith("Talk and building end level"):
        if abs(talk[-1] - build[-1]) / max(talk[-1], build[-1]) >= LEVEL:
            page.flag(f"'level' but ends {talk[-1]:.0f} and {build[-1]:.0f}", title)
        both = re.search(r"both (up|down) about", title)
        if both and not all((v > 100) == (both.group(1) == "up") for v in (talk[-1], build[-1])):
            page.flag(f"'both {both.group(1)}' but ends {talk[-1]:.0f} and {build[-1]:.0f}", title)
        return
    lead = re.match(r"(Talk|Building) has stayed ahead of (talk|building) (the whole time|since (\w+ \d{4}))",
                    title)
    moved = re.match(r"(Talk|Building) moved ahead of (talk|building) in (\w+ \d{4})", title)
    if lead or moved:
        ahead = series[(lead or moved).group(1)]
        behind = series[(lead or moved).group(2).capitalize()]
        if not ahead[-1] > behind[-1]:
            page.flag("leader not ahead at the end", title)
        if lead and lead.group(3) == "the whole time":
            if any(a < b for a, b in zip(ahead, behind)):
                page.flag("'whole time' but the other line led once", title)
            return
        month = parse_month(lead.group(4) if lead else moved.group(3))
        i = index.get(month)
        if i is None or i == 0 or not ahead[i] > behind[i] or behind[i - 1] < ahead[i - 1]:
            page.flag("no crossing at the title's month", title)
            return
        if any(a < b for a, b in zip(ahead[i:], behind[i:])):
            page.flag("lead broken after the title's month", title)
        if lead and len(talk) - i < LONG_LEAD:
            page.flag(f"'since' lead only {len(talk) - i} months", title)
        if moved and len(talk) - i >= LONG_LEAD:
            page.flag(f"'moved ahead' though the lead is {len(talk) - i} months", title)
        return
    if title == "Talk and building keep trading the lead":
        if crossings(talk, build) < MANY_CROSSINGS:
            page.flag(f"'trading' with {crossings(talk, build)} crossings", title)
        return
    page.flag("unknown trend title", title)


def check_callouts(page: Page, title: str) -> None:
    """Callouts: none on a thin side or in the last 3 months; real peaks; lead marks only
    with a "since" title, at its month."""
    result, reasons = page.result, set(evidence_reasons(page.result))
    months = [r.month for r in result.months]
    talk, build = lines(result)
    since = re.search(r"since (\w+ \d{4})$", title)
    for c in page.written.callouts:
        text = f"{c.text} ({c.side}, {c.month:%b %Y}, {c.value:.0f})"
        if c.side == HN and ("thin_hn" in reasons or page.building):
            page.flag("callout on thin talk", text)
        if c.side == GH and {"thin_repos", "concentrated"} & reasons:
            page.flag("callout on thin building", text)
        if c.month in months[-RECENT:]:
            page.flag("callout in the last 3 months", text)
        values = talk if c.side == HN else build
        if " peak · " in c.text:
            if (c.value != max(values) or c.value < PEAK_MIN
                    or c.value < PEAK_OVER_LAST * values[-1]):
                page.flag("peak callout not a real peak", text)
        elif " ahead from " in c.text:
            if since is None or page.building:
                page.flag("lead-change callout without a 'since' title", f"{text} / {title}")
            elif parse_month(since.group(1)) != c.month:
                page.flag("lead-change callout off the title's month", f"{text} / {title}")
        else:
            page.flag("unknown callout", text)


def check_who(page: Page, who: str | None) -> None:
    """Takeaway 03's shares are word for word what Exhibit 03 prints: the biggest repo's
    share equals its bar's label, the top six's equals the caption's."""
    if who is None:
        return
    rows = whos_building(page.result)
    bars = re.findall(r"<span>([^<]+)</span>", whos_building_html(rows))
    caption = who_caption(page.result, rows)
    biggest = re.search(r"holds ([\d.]+%)", who)
    if biggest and (not bars or biggest.group(1) != bars[0]):
        page.flag(f"biggest repo's share differs from its bar {bars[:1]}", who)
    top = re.search(r"the top \w+ ([\d.]+%)", who)
    if top and not caption.endswith(f"hold {top.group(1)}."):
        page.flag(f"top repos' share differs from the caption ({caption})", who)


def check_page(page: Page, reference) -> None:
    """Every rule on one page."""
    takeaways = [plain(t) for t in page.written.takeaways]
    trend = takeaways[0] if takeaways else ""
    stick = next((t for t in takeaways if "were still active a year later" in t), None)
    who = next((t for t in takeaways if "of matched pushes" in t), None)
    titles = [page.written.trend_title, page.written.stick_title, page.written.who_title]
    check_overstatement(page, takeaways + titles + [c.text for c in page.written.callouts])
    check_trend_numbers(page, reference, trend)
    check_patterns(page, reference, trend)
    check_stick(page, reference, stick)
    check_who(page, who)
    if page.written.stick_title.startswith("A ") and (stick is None or PATTERN not in stick):
        page.flag("stick title names a pattern the takeaway doesn't", page.written.stick_title)
    check_title(page, page.written.trend_title)
    check_callouts(page, page.written.trend_title)


def check_findings(con, pages: dict[tuple[str, str], Page], reference) -> list[str]:
    """Home's findings and the category file's Past-year flags against the pages."""
    problems = []
    browse = load_browse(con, DATA_DIR)
    if browse is None:
        return ["Home · category file missing or stale: findings not checked"]
    for row in browse.rows:
        page = pages.get((row.label, "Past year"))
        if page is None:
            continue
        stored = {"talk": row.talk_pattern, "build": row.build_pattern}
        live = {p.side: p.direction
                for p in side_patterns(page.result, reference, building=page.building)}
        if (stored != {"talk": live.get("talk"), "build": live.get("build")}
                or row.year_thin != bool(evidence_reasons(page.result))):
            problems.append(f"{row.label} · category file's Past-year flags differ from the page "
                            f"(stored {stored}, thin {row.year_thin}; page {live})")
    for finding in home_findings(browse):
        row, page = finding.row, pages.get((finding.row.label, "Past year"))
        where = f"{row.label} · Home finding"
        if page is None:
            problems.append(f"{where}: no Past-year page")
            continue
        if row.year_thin or not patterns_allowed(page.result, page.building):
            problems.append(f"{where} · '9 in 10' on thin data: {finding.phrase}")
        trend = plain(page.written.takeaways[0]).lower()
        for clause in finding.phrase.split("; "):
            if clause.lower() not in trend:
                problems.append(f"{where} · not repeated on the topic page: {clause}")
        for name, value, growth in (("talk", row.talk, page.result.hn_growth),
                                    ("build", row.build, page.result.gh_growth)):
            if format_growth(value) != format_growth(growth):
                problems.append(f"{where} · {name} {format_growth(value)} differs from the "
                                f"page's tile {format_growth(growth)}")
    return problems


# Running it --------------------------------------------------------------------------

def printout(page: Page) -> str:
    """One page's titles, takeaways and callouts, for reading."""
    reasons = ", ".join(evidence_reasons(page.result)) or "none"
    out = [f"== {page.topic} · {page.preset} ({page.result.start:%b %Y} – {page.result.end:%b %Y})"
           f"{' · building-only' if page.building else ''} · thin: {reasons}",
           f"  Exhibit 01: {page.written.trend_title}",
           f"  Exhibit 02: {page.written.stick_title}",
           f"  Exhibit 03: {page.written.who_title}"]
    out += [f"  {i:02d} {plain(t)}" for i, t in enumerate(page.written.takeaways, 1)]
    out += [f"  callout: {c.text}" for c in page.written.callouts] or ["  callouts: none"]
    return "\n".join(out)


def main() -> int:
    """Check every category topic at both ranges; print problems; 1 if any."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--printout", type=Path, help="write every page's text here")
    args = parser.parse_args()
    started = time.time()
    con = open_data(DATA_DIR)
    reference = load_reference(con, DATA_DIR)
    if reference is None:
        print("No current reference file: run build_reference first.")
        return 1
    judged = last_judged_year(LAST_MONTH)
    pages: dict[tuple[str, str], Page] = {}
    problems: list[str] = []
    for _, topics in CATEGORIES:
        for label, terms in topics:
            for preset in PRESETS:
                try:
                    result = search(terms, *preset_range(preset, FIRST_MONTH, LAST_MONTH), con)
                except ValueError as error:
                    problems.append(f"{label} · {preset} · search failed: {error}")
                    continue
                building = building_only(result)
                page = Page(label, preset, result, building,
                            report(result, reference, building, judged))
                check_page(page, reference)
                problems += page.problems
                pages[(label, preset)] = page
    problems += check_findings(con, pages, reference)
    if args.printout:
        args.printout.parent.mkdir(parents=True, exist_ok=True)
        args.printout.write_text("\n\n".join(printout(p) for p in pages.values()) + "\n")
    for problem in problems:
        print(problem)
    print(f"{len(pages)} pages checked in {time.time() - started:.0f} s")
    print(f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
