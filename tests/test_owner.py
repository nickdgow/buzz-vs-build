"""Tests for owner marking (Nov 11): the owner's own searches are labeled in the search log."""

from __future__ import annotations

import pytest

from app import owner

GOOD = "0123456789abcdef0123456789abcdef"


@pytest.mark.parametrize("value, expected", [(GOOD, GOOD), ("", None), ("short", None),
                                             ("has spaces in it here", None),
                                             ("quote'and;semicolon-xx", None)])
def test_token_must_be_long_and_cookie_safe(monkeypatch, value, expected):
    monkeypatch.setenv("OWNER_TOKEN", value)
    assert owner.token() == expected


def test_no_token_set_means_the_feature_is_off(monkeypatch):
    monkeypatch.delenv("OWNER_TOKEN", raising=False)
    assert owner.token() is None
    assert not owner.matches(GOOD, None) and not owner.matches(None, None)


def test_matches_only_the_exact_code():
    assert owner.matches(GOOD, GOOD)
    assert not owner.matches(GOOD[:-1] + "0", GOOD)
    assert not owner.matches(None, GOOD) and not owner.matches("", GOOD)
    assert not owner.matches(object(), GOOD)                  # never crashes on odd input


def test_cookie_script_sets_for_a_year_and_clears():
    set_js, clear_js = owner.cookie_script(GOOD), owner.cookie_script(None)
    assert f"bvb_owner={GOOD}" in set_js and "Max-Age=31536000" in set_js
    assert "Path=/" in set_js and "SameSite=Lax" in set_js and "Secure" in set_js
    assert "bvb_owner=;" in clear_js and "Max-Age=0" in clear_js
    assert set_js.startswith("<script>") and set_js.endswith("</script>")
