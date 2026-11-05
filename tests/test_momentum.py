"""Tests for 12-month momentum math and the category signal labels."""

from __future__ import annotations

import pytest

from core.momentum import Cuts, cuts, momentum, percentile, side_state, signal, split, strength


def test_momentum_is_change_in_share_and_none_when_new():
    assert momentum(0.002, 0.003) == pytest.approx(0.5)
    assert momentum(0.0, 0.003) is None


def test_cuts_are_the_20th_median_and_80th_percentiles():
    c = cuts([float(v) for v in range(1, 11)])
    assert (c.low, c.median, c.high) == (pytest.approx(2.2), 5.5, pytest.approx(8.8))


def test_side_state_against_the_cuts():
    c = Cuts(-0.4, -0.2, 0.2)
    assert [side_state(v, c) for v in (0.5, 0.0, -0.6, None)] == [
        "rising", "normal", "fading", "new"]


def test_signal_labels():
    assert signal("new", "rising", False) == "New this year"
    assert signal("rising", "rising", True) == "Thin data"
    assert signal("rising", "rising", False) == "Rising on both"
    assert signal("rising", "fading", False) == "Talk rising"
    assert signal("fading", "rising", False) == "Building rising"
    assert signal("normal", "rising", False) == "Building rising"
    assert signal("fading", "fading", False) == "Fading on both"
    assert signal("fading", "normal", False) == "Talk fading"
    assert signal("normal", "fading", False) == "Building fading"
    assert signal("normal", "normal", False) == "Typical"


def test_percentile_split_and_strength():
    typical = [-0.5, -0.2, 0.0, 0.3]
    assert percentile(0.1, typical) == 0.75
    assert split(0.2, 1.0) == pytest.approx(0.8)
    assert strength(0.2, 1.0) == pytest.approx(0.5)
