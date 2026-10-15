"""Tests for the AI search assist, with a stand-in client (no paid calls)."""

from __future__ import annotations

from types import SimpleNamespace

import anthropic
import pytest

from core import assist
from core.assist import (MAX_EXCLUDE, MAX_INCLUDE, Reply, ReplyTerm, SuggestedTerm, available,
                         clean, clean_term, suggest)


def reply(include=(), exclude=()) -> Reply:
    return Reply(include=[ReplyTerm(term=t, reason=f"why {t}", in_use_since=2015) for t in include],
                 exclude=[ReplyTerm(term=t, reason=f"why {t}", in_use_since=2015) for t in exclude])


class FakeClient:
    """Stands in for anthropic.Anthropic: .messages.parse returns or raises what it's given."""

    def __init__(self, parsed=None, stop_reason="end_turn", error=None):
        self.parsed, self.stop_reason, self.error, self.calls = parsed, stop_reason, error, []
        self.messages = self
        self.beta = SimpleNamespace(messages=self)    # suggest() uses client.beta.messages.parse

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=self.parsed)


def api_error() -> anthropic.APIError:
    """A connection error the way the SDK raises one (it needs a request object)."""
    import httpx2  # anthropic 1.x's HTTP library; see Task 1 step 1
    return anthropic.APIConnectionError(
        request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))


@pytest.mark.parametrize("text, cleaned", [
    ("Computer Vision", "computer vision"), ("visual_slam", "visual slam"), ("c++20", "c++20"),
    ("a, b", None), ("-x", None), ("", None), ("x" * 61, None), ("ros -slam", None)])
def test_clean_term(text, cleaned):
    assert clean_term(text) == cleaned


def test_clean_drops_invalid_terms():
    s = clean("robots", reply(include=["robot vision", "a, b", "-x", "x" * 70]))
    assert [t.term for t in s.include] == ["robot vision"]


def test_clean_removes_duplicates_and_excludes_that_repeat_an_include():
    s = clean("robots", reply(include=["ROS", "ros", "slam"], exclude=["ros", "minecraft"]))
    assert [t.term for t in s.include] == ["ros", "slam"]
    assert [t.term for t in s.exclude] == ["minecraft"]


def test_clean_applies_the_limits_and_trims_reasons():
    long = Reply(include=[ReplyTerm(term=f"term{i}", reason="r" * 200, in_use_since=2015)
                          for i in range(12)],
                 exclude=[ReplyTerm(term=f"no{i}", reason="r", in_use_since=2015) for i in range(6)])
    s = clean("t", long)
    assert (len(s.include), len(s.exclude)) == (MAX_INCLUDE, MAX_EXCLUDE)
    assert len(s.include[0].reason) == 120


def test_clean_needs_one_valid_include_term():
    assert clean("t", reply(include=["a, b"], exclude=["fine"])) is None


def test_suggest_sends_one_request_and_returns_the_cleaned_suggestion():
    client = FakeClient(parsed=reply(include=["computer vision", "visual slam"],
                                     exclude=["robot vacuum"]))
    s = suggest("small robots that see", client)
    assert s.topic == "small robots that see"
    assert s.include == (SuggestedTerm("computer vision", "why computer vision", 2015),
                         SuggestedTerm("visual slam", "why visual slam", 2015))
    assert [t.term for t in s.exclude] == ["robot vacuum"]
    (call,) = client.calls
    assert call["model"] == "claude-sonnet-5-5"      # chosen Oct 14 over Haiku, on quality
    assert call["max_tokens"] == 4096                  # room for adaptive thinking
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert call["fallbacks"] == "default"              # a declined request reroutes, not fails
    assert call["system"] == assist.SYSTEM
    assert call["output_format"] is Reply
    assert "small robots that see" in call["messages"][0]["content"]


@pytest.mark.parametrize("client", [
    FakeClient(error="api"), FakeClient(parsed=reply(include=["x"]), stop_reason="refusal"),
    FakeClient(parsed=reply(include=["x"]), stop_reason="max_tokens"), FakeClient(parsed=None)],
    ids=["api-error", "refusal", "max-tokens", "no-output"])
def test_suggest_returns_none_on_any_failure(client):
    if client.error == "api":
        client.error = api_error()
    assert suggest("topic", client) is None


def test_suggest_returns_none_when_the_reply_fails_validation():
    assert suggest("topic", FakeClient(error=ValueError("bad JSON"))) is None


@pytest.mark.parametrize("value, expected", [("sk-test", True), ("  ", False), (None, False)])
def test_available_checks_only_that_a_key_is_present(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    else:
        monkeypatch.setenv("ANTHROPIC_API_KEY", value)
    assert available() is expected


def test_suggest_returns_none_when_no_credentials_resolve():
    # Found in the Oct 14 quality check: with no key, the SDK raises TypeError (not an
    # APIError) before sending anything. The stand-in raises the same, so no test can
    # ever reach the paid API, even on a machine with a saved Anthropic login.
    error = TypeError("Could not resolve authentication method.")
    assert suggest("topic", FakeClient(error=error)) is None


def test_suggest_returns_none_on_any_sdk_error():
    assert suggest("topic", FakeClient(error=anthropic.CredentialsError("no profile"))) is None


def test_suggest_can_use_another_model():
    client = FakeClient(parsed=reply(include=["ros"]))
    suggest("robots", client, model="claude-haiku-4-5")
    assert client.calls[0]["model"] == "claude-haiku-4-5"



@pytest.mark.parametrize("year, kept", [(2019, 2019), (1800, None), (2100, None)])
def test_clean_keeps_a_plausible_in_use_since_year(year, kept):
    s = clean("t", Reply(include=[ReplyTerm(term="pgvector", reason="r", in_use_since=year)],
                         exclude=[]))
    assert s.include[0].since == kept
