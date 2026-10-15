"""AI search assist: Claude suggests search terms for a fuzzy topic.

Spec: docs/specs/2026-10-14-ai-assist-design.md. One structured-output call.
Every term is cleaned through the search parser, so model text reaches DuckDB
only the way typed text does. Any failure returns None and search carries on.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import anthropic
from pydantic import BaseModel

from core.query import parse_query

# Sonnet 5.5, chosen Oct 14 over the build plan's Haiku after a side-by-side on 10
# topics: far fewer broad terms, more specific ones, about $0.008 a suggestion.
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 4096      # room for adaptive thinking; 1,024 cut 4 of 10 replies short
# A request the model's safeguards decline reroutes inside the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_INCLUDE, MAX_EXCLUDE = 8, 4
MAX_REASON = 120
SYSTEM = """\
You help people search two datasets for a technology topic: Hacker News story \
titles, and GitHub repository names written as owner/project. Suggest search terms \
for the topic the user gives.

How matching works:
- A term matches whole words in a lowercased title or repo name.
- Spaces, hyphens, and underscores between words are interchangeable, and so is \
no separator at all: "machine learning" also matches "machine-learning", \
"machine_learning", and "machinelearning".
- Digits and dots are literal. Add the version and spelling variants people \
actually write: for c++, also c++20 and c++17; for node.js, also nodejs.

Choose terms well:
- Each include term must mean this topic in most of the titles and repo names \
where it appears. Leave out words that usually mean something else, even when \
they are related to the topic.
- Prefer specific technical terms, project and product names, and the spelling \
and version variants people actually write. Neighboring technologies, competitors, \
and general tools used alongside the topic are not the topic.
- An exclude term removes every match that contains it. Use one only for a word \
that often appears together with one of your include terms but signals a different \
meaning. Never exclude a genuine part of the topic. No exclude terms at all is \
often right.
- Give at most 8 include terms and at most 4 exclude terms, each with a short, \
plain-English reason under 15 words.
- For each term, give in_use_since: the year the term came into common use with \
this meaning (for a product or project, the year it launched).
"""


class ReplyTerm(BaseModel):
    term: str
    reason: str
    in_use_since: int      # the year the term came into common use in this meaning


class Reply(BaseModel):
    """The shape Claude must answer in (enforced by structured outputs)."""

    include: list[ReplyTerm]
    exclude: list[ReplyTerm]


@dataclass(frozen=True)
class SuggestedTerm:
    """One suggested term, as search reads it, with the model's reason."""

    term: str
    reason: str
    since: int | None = None    # the model's "in use since" year, if plausible


@dataclass(frozen=True)
class Suggestion:
    """The cleaned terms for one topic."""

    topic: str
    include: tuple[SuggestedTerm, ...]
    exclude: tuple[SuggestedTerm, ...]


def available() -> bool:
    """True when an API key is set. Only its presence is checked; it's never read out."""
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def clean_term(text: str) -> str | None:
    """The term as search reads it, or None unless the parser sees exactly one include term."""
    try:
        query = parse_query(text)
    except ValueError:
        return None
    if len(query.include) != 1 or query.exclude:
        return None
    return query.include[0]


def clean(topic: str, reply: Reply) -> Suggestion | None:
    """Keep valid, distinct terms within the limits; None if no include term survives.

    Include terms are read first, so an exclude term that repeats one is dropped.
    """
    seen: set[str] = set()

    def keep(items: list[ReplyTerm], limit: int) -> tuple[SuggestedTerm, ...]:
        kept = []
        for item in items:
            term = clean_term(item.term)
            if term is None or term in seen:
                continue
            seen.add(term)
            if len(kept) < limit:
                since = item.in_use_since if 1950 <= item.in_use_since <= 2030 else None
                kept.append(SuggestedTerm(term, item.reason.strip()[:MAX_REASON], since))
        return tuple(kept)

    include = keep(reply.include, MAX_INCLUDE)
    exclude = keep(reply.exclude, MAX_EXCLUDE)
    return Suggestion(topic, include, exclude) if include else None


def suggest(topic: str, client, model: str = MODEL) -> Suggestion | None:
    """One call to Claude for `topic`'s terms; None on any failure (never raises)."""
    try:
        response = client.beta.messages.parse(
            model=model, max_tokens=MAX_TOKENS, system=SYSTEM,
            messages=[{"role": "user", "content": f"Topic: {topic}"}],
            output_format=Reply, betas=[FALLBACK_BETA], fallbacks="default")
    # AnthropicError covers API, connection, and credential errors; ValueError a reply
    # that fails validation; TypeError is what the SDK raises when no key resolves.
    except (anthropic.AnthropicError, ValueError, TypeError):
        return None
    if response.stop_reason in ("refusal", "max_tokens") or response.parsed_output is None:
        return None
    return clean(topic, response.parsed_output)
