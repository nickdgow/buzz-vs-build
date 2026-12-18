"""Tests for 12-month momentum math and the category signal labels."""

from __future__ import annotations

import pytest

from core.momentum import (Cuts, beyond, cuts, gap_size, momentum, percentile, side_state, signal,
                           strength)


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
    # Nov 5 review: relative words, since the typical topic itself fell this year.
    assert signal("new", "rising", False) == "New this year"
    assert signal("rising", "rising", True) == "Thin data"
    assert signal("rising", "rising", False) == "Outpacing on both"
    assert signal("rising", "fading", False) == "Talk outpacing"
    assert signal("fading", "rising", False) == "Building outpacing"
    assert signal("normal", "rising", False) == "Building outpacing"
    assert signal("fading", "fading", False) == "Lagging on both"
    assert signal("fading", "normal", False) == "Talk lagging"
    assert signal("normal", "fading", False) == "Building lagging"
    assert signal("normal", "normal", False) == "Typical"


def test_percentile_gap_size_and_strength():
    typical = [-0.5, -0.2, 0.0, 0.3]
    assert percentile(0.1, typical) == 0.75
    # Size of the split: vibe coding (talk -42%, building +224%) beats fine-tuning (+29%, -47%).
    assert gap_size(-0.42, 2.24) == pytest.approx(1.7203, abs=1e-3)
    assert gap_size(-0.42, 2.24) > gap_size(0.29, -0.47)
    assert strength(0.2, 1.0) == pytest.approx(0.5)


def test_gap_size_survives_a_share_that_fell_to_zero():
    # Final review: momentum is -1.0 when a side's latest share is 0; log1p(-1) raised.
    assert gap_size(-1.0, 0.5) > gap_size(-0.9, 0.5)
    assert gap_size(-1.0, -1.0) == 0.0


def test_quiet_signal_uses_building_only():
    # Taxonomy v2: topics with too little HN talk are rated on building alone.
    assert signal("rising", "rising", False, quiet=True) == "Building outpacing"
    assert signal("rising", "fading", False, quiet=True) == "Building lagging"
    assert signal("fading", "normal", False, quiet=True) == "Typical"
    assert signal("new", "rising", False, quiet=True) == "Building outpacing"   # no talk a year ago is normal here
    assert signal("normal", "new", False, quiet=True) == "New this year"


def test_beyond_counts_strictly_and_needs_enough_terms():
    others = [float(i) for i in range(20)]           # 0..19
    assert beyond(19.5, others) == "high"            # all 20 below
    assert beyond(17.5, others) == "high"            # 18 of 20 below = 90%
    assert beyond(16.5, others) is None              # 17 of 20 = 85%
    assert beyond(1.5, others) == "low"              # 18 of 20 above
    assert beyond(17.0, others) is None              # ties never help: 17 below
    assert beyond(99.0, others[:19]) is None         # fewer than MIN_MARKET_TERMS
