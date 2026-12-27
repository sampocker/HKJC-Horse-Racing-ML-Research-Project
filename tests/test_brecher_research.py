"""Checks against verified original print and synthetic timestamped histories."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from hkjc.research.brecher import (
    HistoricalValue,
    normalized_position,
    recency_weight,
    standardized_normalized_time,
    weighted_history_mean,
)


@pytest.mark.parametrize(
    "days,printed", [(7, 0.911), (14, 0.830), (21, 0.756), (30, 0.670), (90, 0.301), (180, 0.091)]
)
def test_original_printed_recency_table(days, printed):
    assert recency_weight(days, scale_days=75, cap_days=180) == pytest.approx(printed, abs=0.0005)


def test_age_cap_preserves_old_history_instead_of_removing_it():
    assert recency_weight(365, scale_days=75, cap_days=180) == recency_weight(
        180,
        scale_days=75,
        cap_days=180,
    )
    assert recency_weight(0, scale_days=75, cap_days=180) == 1


@pytest.mark.parametrize(
    "age,scale,cap",
    [
        (-1, 75, 180),
        (1, 0, 180),
        (1, 75, 0),
        (1, -1, 180),
        (float("nan"), 75, 180),
        (1, float("inf"), 180),
        (True, 75, 180),
        (1, 75, float("nan")),
    ],
)
def test_invalid_decay_inputs(age, scale, cap):
    with pytest.raises(ValueError):
        recency_weight(age, scale_days=scale, cap_days=cap)


def test_printed_five_runner_position_example_and_field_symmetry():
    assert [normalized_position(p, 5) for p in range(1, 6)] == pytest.approx(
        [0.4, 0.2, 0, -0.2, -0.4]
    )
    assert sum(normalized_position(p, 12) for p in range(1, 13)) == pytest.approx(0)
    assert normalized_position(3, 12) > normalized_position(3, 3)
    assert normalized_position(1, 12) == pytest.approx(-normalized_position(12, 12))


@pytest.mark.parametrize(
    "position,field", [(0, 12), (13, 12), (1, 0), (1, 2.5), (1.5, 12), (True, 12), (1, True)]
)
def test_unknown_or_invalid_positions_not_imputed(position, field):
    with pytest.raises(ValueError):
        normalized_position(position, field)


def test_time_sign_track_correction_and_unit_invariance():
    assert standardized_normalized_time(70, track_adjustment=0, base_time=70) == 0
    assert standardized_normalized_time(69, track_adjustment=0, base_time=70) < 0
    assert standardized_normalized_time(71, track_adjustment=0, base_time=70) > 0
    assert standardized_normalized_time(71, track_adjustment=-1, base_time=70) == 0
    seconds = standardized_normalized_time(71, track_adjustment=-0.5, base_time=70)
    assert standardized_normalized_time(71000, track_adjustment=-500, base_time=70000) == seconds


@pytest.mark.parametrize(
    "elapsed,adjustment,base",
    [(0, 0, 70), (70, 0, 0), (70, -71, 70), (70, float("nan"), 70), (float("inf"), 0, 70)],
)
def test_invalid_times(elapsed, adjustment, base):
    with pytest.raises(ValueError):
        standardized_normalized_time(elapsed, track_adjustment=adjustment, base_time=base)


def test_future_and_late_published_values_cannot_change_mean():
    cutoff = datetime(2026, 12, 29, 10, tzinfo=UTC)
    recent = HistoricalValue(cutoff - timedelta(days=7), cutoff - timedelta(days=6), 100.0)
    old = HistoricalValue(cutoff - timedelta(days=30), cutoff - timedelta(days=29), 50.0)
    base = weighted_history_mean([recent, old], as_of=cutoff, scale_days=75, cap_days=180)
    assert 75 < base < 100
    unavailable = HistoricalValue(cutoff - timedelta(days=1), cutoff + timedelta(seconds=1), 1e6)
    future = HistoricalValue(cutoff + timedelta(days=1), cutoff + timedelta(days=1), -1e6)
    at_cutoff = HistoricalValue(cutoff, cutoff, -1e6)
    assert (
        weighted_history_mean(
            [recent, old, unavailable, future, at_cutoff], as_of=cutoff, scale_days=75, cap_days=180
        )
        == base
    )


def test_missing_history_and_timezone_equivalence():
    cutoff = datetime(2026, 12, 29, 10, tzinfo=UTC)
    hkt = timezone(timedelta(hours=8))
    record = HistoricalValue(cutoff - timedelta(days=7), cutoff - timedelta(days=6), 5.0)
    assert weighted_history_mean([], as_of=cutoff, scale_days=75, cap_days=180) is None
    assert (
        weighted_history_mean([record], as_of=cutoff.astimezone(hkt), scale_days=75, cap_days=180)
        == 5
    )


def test_very_small_decay_scale_keeps_mean_finite_and_in_range():
    cutoff = datetime(2026, 12, 29, 10, tzinfo=UTC)
    rows = [
        HistoricalValue(cutoff - timedelta(days=i), cutoff - timedelta(days=i), float(i))
        for i in [30, 60, 90]
    ]
    assert weighted_history_mean(rows, as_of=cutoff, scale_days=0.0001, cap_days=180) == 30


def test_history_requires_valid_event_and_availability_times():
    now = datetime(2026, 12, 29, 10, tzinfo=UTC)
    with pytest.raises(ValueError, match="before"):
        HistoricalValue(now, now - timedelta(seconds=1), 5.0)
    with pytest.raises(ValueError, match="timezone"):
        HistoricalValue(now.replace(tzinfo=None), now, 5.0)
    with pytest.raises(ValueError, match="finite"):
        HistoricalValue(now, now, float("nan"))
