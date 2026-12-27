"""Strict paired out-of-sample test for market, fundamental and video-enhanced forecasts.

Input file: a JSON object with a "races" array. Each race has a unique
race_id, race_date, winner_horse_id, post_time_utc, and predictions:
 {"market": {"timestamp_utc": "...Z", "probabilities": {"HK_...": 0.4, ...}},
  "fundamental": {...}, "video_enhanced": {...}}.
All forecasts must be timestamped BEFORE post_time_utc, have exactly matching
runner IDs and probabilities summing to one.

Output: per-model winner log loss, multiclass Brier, tie-adjusted top-pick
accuracy, calibration bins, and paired losses with a meeting-cluster bootstrap.
LOWER loss is better. Calendar dates are Hong Kong dates. Races on the same
date are resampled together (conservative when venue is absent).
No model is fitted here; this is a blinded experiment scoring utility.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

MODELS = ("market", "fundamental", "video_enhanced")


def moment(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a nonempty ISO string")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamps must include timezone")
    return dt.astimezone(UTC)


def score_race(race: dict) -> dict:
    if not isinstance(race, dict):
        raise ValueError("race must be an object")
    field = race.get("runner_ids")
    if (
        not isinstance(field, list)
        or len(field) < 2
        or any(not isinstance(h, str) or not h.strip() for h in field)
        or len(set(field)) != len(field)
    ):
        raise ValueError("field must have distinct runners")
    if race.get("winner_horse_id") not in field:
        raise ValueError("winner not in declared field")
    post = moment(race.get("post_time_utc"))
    if not isinstance(race.get("race_id"), str) or not race["race_id"].strip():
        raise ValueError("race identity and date required")
    try:
        day = date.fromisoformat(race["race_date"])
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("race_date must be an ISO calendar date") from exc
    if race["race_date"] != day.isoformat():
        raise ValueError("race_date must use YYYY-MM-DD")
    if day != post.astimezone(ZoneInfo("Asia/Hong_Kong")).date():
        raise ValueError("race_date does not match Hong Kong post date")
    predictions = race.get("predictions")
    if not isinstance(predictions, dict) or not all(name in predictions for name in MODELS):
        raise ValueError("all three model forecasts are required")
    scores = {}
    for name in MODELS:
        forecast = predictions[name]
        if not isinstance(forecast, dict):
            raise ValueError(f"{name}: forecast must be an object")
        ts = moment(forecast.get("timestamp_utc"))
        if ts >= post:
            raise ValueError(f"{name}: forecast timestamp not pre-post")
        # Optional provenance is checked when supplied. A timestamp alone does
        # not establish that training/features were free of future information.
        for key in ("training_cutoff_utc", "features_available_at_utc"):
            if key in forecast and moment(forecast[key]) > ts:
                raise ValueError(f"{name}: {key} later than forecast")
        probs = forecast.get("probabilities")
        if not isinstance(probs, dict) or set(probs) != set(field):
            raise ValueError(f"{name}: runner mismatch")
        if not all(
            type(x) in (int, float) and math.isfinite(x) and 0 < x < 1 for x in probs.values()
        ):
            raise ValueError(f"{name}: probability outside (0,1)")
        if abs(sum(probs.values()) - 1) > 1e-5:
            raise ValueError(f"{name}: probabilities do not sum to one")
        winner = race["winner_horse_id"]
        logloss = -math.log(probs[winner])
        brier = sum((probs[h] - (1 if h == winner else 0)) ** 2 for h in field)
        favorites = [h for h in field if probs[h] == max(probs.values())]
        scores[name] = {
            "log_loss": logloss,
            "brier": brier,
            "top_pick_correct": 1 / len(favorites) if winner in favorites else 0.0,
        }
    return scores


def _ci(
    values: list[float],
    *,
    clusters: list[str] | None = None,
    seed: int = 2026,
    repetitions: int = 2000,
) -> list[float | None]:
    if type(repetitions) is not int or repetitions < 100:
        raise ValueError("bootstrap requires at least 100 repetitions")
    if not values or not all(math.isfinite(x) for x in values):
        raise ValueError("bootstrap requires finite differences")
    if clusters is None:
        clusters = [str(i) for i in range(len(values))]
    if len(clusters) != len(values):
        raise ValueError("cluster and race counts differ")
    groups: dict[str, list[float]] = {}
    for cluster, value in zip(clusters, values, strict=True):
        groups.setdefault(cluster, []).append(value)
    if len(groups) < 2:
        return [None, None]
    rng = random.Random(seed)
    # Resample whole meetings, preserving the race-weighted estimand even
    # when meetings contain different numbers of eligible races.
    totals = [(sum(group), len(group)) for group in groups.values()]
    draws = []
    for _ in range(repetitions):
        selected = [totals[rng.randrange(len(totals))] for _ in totals]
        draws.append(sum(s for s, _ in selected) / sum(n for _, n in selected))
    draws.sort()
    return [
        round(draws[int(0.025 * repetitions)], 6),
        round(draws[int(0.975 * repetitions) - 1], 6),
    ]


def evaluate(data: dict, *, seed: int = 2026, repetitions: int = 2000) -> dict:
    races = data.get("races") if isinstance(data, dict) else None
    if not isinstance(races, list) or not races:
        raise ValueError("no scored races")
    # Validate first so malformed IDs/fields fail with an explicit error.
    rows = [score_race(r) for r in races]
    ids = [r["race_id"] for r in races]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate race IDs")
    # Each race is scored once; no per-runner pseudoreplication.
    # Meeting-day clusters protect against shared going/weather and other
    # within-meeting dependence. Do not invent additional independent units.
    clusters = [r["race_date"] for r in races]
    summary = {
        name: {
            "mean_log_loss": round(mean(r[name]["log_loss"] for r in rows), 6),
            "mean_brier": round(mean(r[name]["brier"] for r in rows), 6),
            "top_pick_accuracy": round(mean(r[name]["top_pick_correct"] for r in rows), 6),
        }
        for name in MODELS
    }
    for name in MODELS:
        bins = [[] for _ in range(10)]
        for race in races:
            for horse, probability in race["predictions"][name]["probabilities"].items():
                bins[min(9, int(probability * 10))].append(
                    (probability, int(horse == race["winner_horse_id"]))
                )
        summary[name]["calibration_bins"] = [
            {
                "lower": i / 10,
                "upper": (i + 1) / 10,
                "runner_count": len(bucket),
                "mean_probability": mean(p for p, _ in bucket) if bucket else None,
                "win_frequency": mean(y for _, y in bucket) if bucket else None,
            }
            for i, bucket in enumerate(bins)
        ]
    comparisons = {}
    for a, b in (
        ("fundamental", "market"),
        ("video_enhanced", "fundamental"),
        ("video_enhanced", "market"),
    ):
        differences = [r[a]["log_loss"] - r[b]["log_loss"] for r in rows]
        comparisons[f"{a}_minus_{b}"] = {
            "mean_delta_log_loss": round(mean(differences), 6),
            "bootstrap_95pct_interval": _ci(
                differences,
                clusters=clusters,
                seed=seed,
                repetitions=repetitions,
            ),
            "interpretation": "negative = first model better",
        }
    return {
        "number_of_races": len(races),
        "number_of_meeting_days": len(set(clusters)),
        "models": summary,
        "comparisons": comparisons,
        "bootstrap": {
            "unit": "Hong Kong meeting date",
            "seed": seed,
            "repetitions": repetitions,
            "interval_available": len(set(clusters)) >= 2,
        },
        "per_race": [
            {"race_id": r["race_id"], "race_date": r["race_date"], "scores": scores}
            for r, scores in zip(races, rows, strict=True)
        ],
        "top_pick_tie_policy": "equal credit among exact tied favorites",
        "warning": (
            "Exploratory only: training, model selection and odds timestamps "
            "must be audited separately. Metadata checks cannot prove provenance. "
            "Intervals are unavailable with fewer than two meeting days; "
            "few meeting days give unreliable uncertainty estimates."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results = evaluate(json.loads(args.predictions.read_text(encoding="utf-8")))
    payload = json.dumps(results, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")


if __name__ == "__main__":
    main()
