"""Strict paired out-of-sample test for market, fundamental and video-enhanced forecasts.

Input file: a JSON object with a "races" array. Each race has a unique
race_id, race_date, winner_horse_id, post_time_utc, and predictions:
 {"market": {"timestamp_utc": "...Z", "probabilities": {"HK_...": 0.4, ...}},
  "fundamental": {...}, "video_enhanced": {...}}.
All forecasts must be timestamped BEFORE post_time_utc, have exactly matching
runner IDs and probabilities summing to one.

Output: per-model winner log loss, multiclass Brier, top-pick accuracy and
paired per-race delta loss with a race-level bootstrap CI. LOWER is better.
No model is fitted here; this is a blinded experiment scoring utility.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from datetime import datetime
from pathlib import Path
from statistics import mean

MODELS = ("market", "fundamental", "video_enhanced")


def moment(value: str) -> datetime:
    from datetime import timezone
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamps must include timezone")
    return dt.astimezone(timezone.utc)


def score_race(race: dict) -> dict:
    field = list(race["runner_ids"])
    if len(field) < 2 or len(set(field)) != len(field):
        raise ValueError("field must have distinct runners")
    if race["winner_horse_id"] not in field:
        raise ValueError("winner not in declared field")
    post = moment(race["post_time_utc"])
    if not race.get("race_id") or not race.get("race_date"):
        raise ValueError("race identity and date required")
    scores = {}
    for name in MODELS:
        forecast = race["predictions"][name]
        ts = moment(forecast["timestamp_utc"])
        if ts >= post:
            raise ValueError(f"{name}: forecast timestamp not pre-post")
        probs = forecast["probabilities"]
        if set(probs) != set(field):
            raise ValueError(f"{name}: runner mismatch")
        if not all(isinstance(x, (int, float)) and math.isfinite(x) and 0 < x < 1 for x in probs.values()):
            raise ValueError(f"{name}: probability outside (0,1)")
        if abs(sum(probs.values()) - 1) > 1e-5:
            raise ValueError(f"{name}: probabilities do not sum to one")
        winner = race["winner_horse_id"]
        logloss = -math.log(probs[winner])
        brier = sum((probs[h] - (1 if h == winner else 0))**2 for h in field)
        favorite = max(field, key=lambda h: probs[h])
        scores[name] = {
            "log_loss": logloss,
            "brier": brier,
            "top_pick_correct": int(favorite == winner),
        }
    return scores


def _ci(values: list[float], *, seed: int = 2026, repetitions: int = 2000) -> list[float]:
    if len(values) < 2:
        return [math.nan, math.nan]
    rng = random.Random(seed)
    n = len(values)
    draws = sorted(
        mean(values[rng.randrange(n)] for _ in range(n))
        for _ in range(repetitions)
    )
    return [round(draws[int(.025*repetitions)], 6),
            round(draws[int(.975*repetitions)-1], 6)]


def evaluate(data: dict) -> dict:
    races = data["races"]
    if not races:
        raise ValueError("no scored races")
    ids = [r["race_id"] for r in races]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate race IDs")
    # Each race is scored once; no per-runner pseudoreplication.
    rows = [score_race(r) for r in races]
    summary = {
        name: {
            "mean_log_loss": round(mean(r[name]["log_loss"] for r in rows), 6),
            "mean_brier": round(mean(r[name]["brier"] for r in rows), 6),
            "top_pick_accuracy": round(mean(r[name]["top_pick_correct"] for r in rows), 6),
        }
        for name in MODELS
    }
    comparisons = {}
    for a, b in (("fundamental", "market"),
                 ("video_enhanced", "fundamental"),
                 ("video_enhanced", "market")):
        differences = [r[a]["log_loss"]-r[b]["log_loss"] for r in rows]
        comparisons[f"{a}_minus_{b}"] = {
            "mean_delta_log_loss": round(mean(differences), 6),
            "bootstrap_95pct_interval": _ci(differences),
            "interpretation": "negative = first model better",
        }
    return {"number_of_races": len(races), "models": summary, "comparisons": comparisons,
            "warning": ("Exploratory only: training, model selection and odds timestamps "
                        "must be audited separately. Small samples have wide uncertainty.")}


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
