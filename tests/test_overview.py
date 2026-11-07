"""Tests for the topic overview (result page redesign, Nov 6), with a stand-in client."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import pytest

from core import overview
from core.overview import (AI_SOURCE, CATEGORY_SOURCE, Overview, Reply, about_this_search,
                           category_overview, describe, title_for, within_limits)
from core.query import parse_query

TEXT = ("Zero trust is a security model that checks every request. "
        "It replaces the trusted network inside the firewall.")


class FakeClient:
    """Stands in for anthropic.Anthropic: .beta.messages.parse returns or raises what it's given."""

    def __init__(self, parsed=None, stop_reason="end_turn", error=None):
        self.parsed, self.stop_reason, self.error, self.calls = parsed, stop_reason, error, []
        self.beta = SimpleNamespace(messages=self)

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=self.parsed)


def test_category_overview_matches_parsed_terms(tmp_path):
    path = tmp_path / "overviews.json"
    path.write_text(json.dumps({"Zero trust": {"terms": "zero trust", "text": TEXT},
                                "Go": {"terms": "golang", "text": "Go is a language. It is fast."}}))
    found = category_overview(parse_query("Zero Trust"), path)        # same parsed terms
    assert found == Overview("Zero trust", TEXT, CATEGORY_SOURCE)
    assert category_overview(parse_query("zero trust, zta"), path) is None
    assert category_overview(parse_query("zero trust"), tmp_path / "missing.json") is None


def test_describe_returns_text_from_a_fake_reply():
    client = FakeClient(Reply(known=True, description=TEXT))
    assert describe("zero trust", ["Netbird – Open Source Zero Trust Networking"],
                    ["acme/zero-trust"], client) == TEXT
    assert len(client.calls) == 1 and client.calls[0]["model"] == overview.MODEL


@pytest.mark.parametrize("client", [
    FakeClient(Reply(known=False, description="")),
    FakeClient(Reply(known=True, description="One sentence only.")),
    FakeClient(Reply(known=True, description="One. Two. Three. Four. Five.")),
    FakeClient(Reply(known=True, description=TEXT), stop_reason="refusal"),
    FakeClient(Reply(known=True, description=TEXT), stop_reason="max_tokens"),
])
def test_describe_unusable_when_the_reply_cannot_be_shown(client):
    # Final review (Nov 6): an answered but unusable reply is remembered, so reruns don't pay again.
    assert describe("zero trust", [], [], client) == overview.UNUSABLE


@pytest.mark.parametrize("client", [FakeClient(None), FakeClient(error=ValueError("bad reply"))])
def test_describe_none_when_the_call_failed(client):
    assert describe("zero trust", [], [], client) is None


def test_describe_prompt_carries_matched_titles_and_repos():
    client = FakeClient(Reply(known=True, description=TEXT))
    describe("rust", [f"story {i}" for i in range(15)], [f"acme/repo{i}" for i in range(15)], client)
    prompt = client.calls[0]["messages"][0]["content"]
    assert "rust" in prompt and "story 9" in prompt and "acme/repo9" in prompt
    assert "story 10" not in prompt and "acme/repo10" not in prompt          # 10 of each


def test_about_this_search_states_counts_and_dates():
    card = about_this_search("zero trust", 311, 129, date(2021, 6, 1), date(2026, 5, 1))
    assert card.title == "About this search"
    assert card.text == ("“zero trust” matched 311 Hacker News stories and 129 GitHub repos "
                         "from Jun 2021 to May 2026.")
    assert card.source == ""


def test_title_for_uses_the_first_term():
    assert title_for(parse_query("zephyr, zephyrproject")) == "Zephyr"
    assert title_for(parse_query("node.js, nodejs")) == "Node.js"


def test_overview_limits_fall_back_after_20_a_day():
    assert within_limits(19, [], 1000.0)
    assert not within_limits(20, [], 1000.0)                                   # 20 a day overall
    assert not within_limits(0, [1000.0 - i for i in range(10)], 1000.0)      # 10 an hour each
    assert within_limits(0, [1000.0 - 3700] * 10, 1000.0)                     # older than an hour
