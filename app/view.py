"""Display-ready values for the Streamlit app.

Spec: docs/specs/2026-10-07-streamlit-prototype-design.md. No Streamlit calls
here, so every rule is testable without a browser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

from core.search import MIN_REPOS, MIN_STORIES, RepoMatch, SearchResult, StoryMatch
from core.verdict import Verdict

DASH = "—"
NO_MATCHES = "No matches."
HN, GH = "Hacker News", "GitHub"
# Characters Streamlit's Markdown treats as formatting; `$` starts LaTeX math.
_MARKDOWN = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$])")


@dataclass(frozen=True)
class Tile:
    """One headline tile: a label, its value as shown, and a one-line caption."""

    label: str
    value: str
    caption: str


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


def tiles(result: SearchResult) -> tuple[Tile, Tile, Tile]:
    """The three headline tiles: HN growth, GitHub growth, signal-to-code now."""
    span = f"{month_label(result.start)} to {month_label(result.end)}"
    return (
        Tile("Hacker News growth", format_growth(result.hn_growth),
             f"Change in share of HN stories, {span}"),
        Tile("GitHub growth", format_growth(result.gh_growth),
             f"Change in share of GitHub pushes, {span}"),
        Tile("Signal-to-code", format_ratio(result.signal_to_code_now),
             "Above 1 = talk outpacing code"),
    )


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
    caveat = CAVEAT.format(terms=v.market_terms)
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
        return "Pick a range of at least 4 years to see a verdict."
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
