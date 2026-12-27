"""Deterministic Benter (1994) math checks; no live network access needed."""
from __future__ import annotations

import math

import pytest

from hkjc.research.benter import (
    combined_probs,
    finish_place_probabilities,
    incremental_r2,
    ordered_top_three,
    public_from_dividends,
    pseudo_r2,
    winner_log_loss,
)


def test_public_odds_normalization() -> None:
    result = public_from_dividends([2.0, 4.0, 4.0], takeout=0.175)
    assert result == pytest.approx([0.5, 0.25, 0.25])


def test_combined_identity_and_single_component() -> None:
    f, p = [0.6, 0.3, 0.1], [0.2, 0.3, 0.5]
    assert combined_probs(f, p, alpha=1, beta=0) == pytest.approx(f)
    assert combined_probs(f, p, alpha=0, beta=1) == pytest.approx(p)
    result = combined_probs(f, p, alpha=0.7, beta=1.1)
    assert sum(result) == pytest.approx(1)
    assert all(x > 0 for x in result)


def test_likelihood_and_incremental_r2() -> None:
    race1 = ([0.5, 0.3, 0.2], 0)
    race2 = ([0.1, 0.1, 0.8], 2)
    assert winner_log_loss(race1[0], race1[1]) == pytest.approx(-math.log(0.5))
    assert pseudo_r2([race1, race2]) > 0
    assert incremental_r2([race1], [race1]) == pytest.approx(0)
    improved = [([0.7, 0.2, 0.1], 0), ([0.05, 0.1, 0.85], 2)]
    assert incremental_r2([race1, race2], improved) > 0


def test_corrected_harville_probabilities_normalize() -> None:
    p = [0.55, 0.25, 0.15, 0.05]
    orders = ordered_top_three(p, gamma=0.81, delta=0.65)
    assert len(orders) == 4 * 3 * 2
    assert sum(orders.values()) == pytest.approx(1)
    output = finish_place_probabilities(p, gamma=0.81, delta=0.65)
    for key in ("first", "second", "third"):
        assert sum(output[key]) == pytest.approx(1)
    assert sum(output["top_two"]) == pytest.approx(2)
    assert sum(output["top_three"]) == pytest.approx(3)
    assert all(output["top_two"][i] <= output["top_three"][i] <= 1 for i in range(4))


def test_standard_harville_when_exponents_equal_one() -> None:
    p = [0.6, 0.3, 0.1]
    orders = ordered_top_three(p, gamma=1, delta=1)
    assert orders[(0, 1, 2)] == pytest.approx(
        p[0] * p[1] / (1 - p[0]) * p[2] / (1 - p[0] - p[1])
    )


def test_invalid_or_incomplete_data_is_rejected() -> None:
    with pytest.raises(ValueError):
        public_from_dividends([0.0, 5.0])
    with pytest.raises(ValueError):
        combined_probs([0.3, 0.7], [0.2, 0.3, 0.5], alpha=1, beta=1)
    with pytest.raises(ValueError):
        ordered_top_three([0.5, 0.5], gamma=0.81, delta=0.65)
    with pytest.raises(ValueError):
        incremental_r2([([0.3, 0.7], 0)], [([0.3, 0.7], 1)])
