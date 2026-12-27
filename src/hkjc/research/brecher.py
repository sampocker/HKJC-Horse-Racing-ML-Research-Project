"""Printed-text Brecher (1980) chapter 6 feature building blocks.

Source: the user-supplied scan, printed pp. 6-1/6-2, 6-4 and 6-8.
Handwritten annotations are excluded. These are not fitted HKJC forecasts.
Decay settings and time normalizers must be selected using prior data only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import exp, fsum, isfinite


def _finite(value: float, label: str) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{label} must be finite numeric data")
    return float(value)


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone-aware datetime required")
    return value.astimezone(UTC)


def _decay_settings(scale_days: float, cap_days: float) -> tuple[float, float]:
    scale = _finite(scale_days, "scale_days")
    cap = _finite(cap_days, "cap_days")
    if scale <= 0 or cap <= 0:
        raise ValueError("decay scale and age cap must be positive")
    return scale, cap


def recency_weight(days_ago: float, *, scale_days: float, cap_days: float) -> float:
    """exp(-min(age, cap)/scale), printed pp. 6-1/6-2.

    The book used scale=75 and cap=180 days, chosen by judgment rather than
    statistical estimation. Callers explicitly supply settings; they are not
    presumed optimal for present-day HKJC racing. The cap floors old weights;
    it does NOT discard observations older than the cap.
    """
    age = _finite(days_ago, "days_ago")
    scale, cap = _decay_settings(scale_days, cap_days)
    if age < 0:
        raise ValueError("days_ago cannot refer to a future event")
    return exp(-min(age, cap) / scale)


def normalized_position(position: int, field_size: int) -> float:
    """Printed p. 6-4: 0.5 - (ordinal_position - 0.5)/actual_starters.

    Higher is better. Use the historical field's actual starters, excluding
    scratches. Dead heats and nonfinishers need an explicit separate policy;
    this primitive accepts only valid integer ordinal positions.
    """
    if type(field_size) is not int or field_size < 1:
        raise ValueError("field_size must be a positive integer")
    if type(position) is not int or not 1 <= position <= field_size:
        raise ValueError("position must be an integer within the historical field")
    return 0.5 - (position - 0.5) / field_size


def standardized_normalized_time(
    elapsed_time: float,
    *,
    track_adjustment: float,
    base_time: float,
) -> float:
    """Printed p. 6-8: (elapsed time + track normalization factor)/base - 1.

    All three inputs must share a time unit. Lower (more negative) is faster.
    No historical US coefficients, beaten-length conversion, base-time model
    or track variant is invented here. The caller must establish availability
    of EVERY input before using the result for a later-race forecast.
    """
    elapsed = _finite(elapsed_time, "elapsed_time")
    adjustment = _finite(track_adjustment, "track_adjustment")
    base = _finite(base_time, "base_time")
    adjusted = elapsed + adjustment
    if elapsed <= 0 or base <= 0 or not isfinite(adjusted) or adjusted <= 0:
        raise ValueError("elapsed, base and adjusted times must be positive and finite")
    result = adjusted / base - 1
    if not isfinite(result):
        raise ValueError("normalized time is not finite")
    return result


@dataclass(frozen=True)
class HistoricalValue:
    """A completed historical performance and when its derived value was known.

    Availability includes all normalizer inputs, not just race completion.
    This timestamp contract is our modern audit extension to the book.
    """

    event_time: datetime
    available_at: datetime
    value: float

    def __post_init__(self) -> None:
        if _utc(self.available_at) < _utc(self.event_time):
            raise ValueError("historical outcome cannot be available before its event")
        _finite(self.value, "historical value")


def weighted_history_mean(
    history: Sequence[HistoricalValue],
    *,
    as_of: datetime,
    scale_days: float,
    cap_days: float,
) -> float | None:
    """Recency-weighted mean of completed, already available performances.

    Excludes events at/after the forecast cutoff and values available later.
    No eligible history returns None, never a fabricated zero performance.
    The function operates on ONE runner and ONE feature at a time. It does
    not verify provenance, deduplicate observations or select hyperparameters.
    """
    cutoff = _utc(as_of)
    scale, cap = _decay_settings(scale_days, cap_days)
    eligible = [
        observation
        for observation in history
        if _utc(observation.event_time) < cutoff and _utc(observation.available_at) <= cutoff
    ]
    if not eligible:
        return None
    ages = [min((cutoff - _utc(o.event_time)).total_seconds() / 86400, cap) for o in eligible]
    # A common rescaling cancels in the weighted mean. Give the newest record
    # weight one to avoid all weights underflowing under very short scales.
    youngest = min(ages)
    weights = [exp(-(age - youngest) / scale) for age in ages]
    total = fsum(weights)
    # Normalize before multiplying to keep finite weighted means in range even
    # when individual inputs are close to the largest representable float.
    return fsum((w / total) * o.value for w, o in zip(weights, eligible, strict=True))
