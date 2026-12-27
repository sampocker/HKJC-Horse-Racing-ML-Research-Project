"""Offline scoring and input-integrity tests; all examples are synthetic."""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "evaluate_video_ablation.py"
SPEC = importlib.util.spec_from_file_location("video_ablation", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def race(race_id="synthetic-HV-R1", day="2026-12-01"):
    return {
        "race_id": race_id,
        "race_date": day,
        "runner_ids": ["synthetic-A", "synthetic-B", "synthetic-C"],
        "winner_horse_id": "synthetic-A",
        "post_time_utc": f"{day}T11:00:00Z",
        "predictions": {
            name: {
                "timestamp_utc": f"{day}T10:55:00Z",
                "probabilities": dict(
                    zip(
                        ["synthetic-A", "synthetic-B", "synthetic-C"],
                        values,
                        strict=True,
                    )
                ),
            }
            for name, values in (
                ("market", [0.5, 0.3, 0.2]),
                ("fundamental", [0.4, 0.35, 0.25]),
                ("video_enhanced", [0.6, 0.25, 0.15]),
            )
        },
    }


def test_hand_calculated_scores_and_paired_signs():
    result = MODULE.evaluate({"races": [race()]})
    market = result["models"]["market"]
    assert market["mean_log_loss"] == pytest.approx(-math.log(0.5), abs=1e-6)
    assert market["mean_brier"] == pytest.approx(0.38)
    assert market["top_pick_accuracy"] == 1
    comparisons = result["comparisons"]
    assert comparisons["fundamental_minus_market"]["mean_delta_log_loss"] > 0
    assert comparisons["video_enhanced_minus_fundamental"]["mean_delta_log_loss"] < 0
    assert comparisons["video_enhanced_minus_market"]["bootstrap_95pct_interval"] == [None, None]
    assert result["per_race"][0]["race_id"] == "synthetic-HV-R1"


def test_single_meeting_has_no_interval_even_with_many_races():
    result = MODULE.evaluate({"races": [race(f"synthetic-R{i}") for i in range(9)]})
    assert result["number_of_races"] == 9
    assert result["number_of_meeting_days"] == 1
    assert result["bootstrap"]["interval_available"] is False
    assert all(
        c["bootstrap_95pct_interval"] == [None, None] for c in result["comparisons"].values()
    )


def test_two_meetings_and_reproducibility():
    data = {"races": [race(), race("synthetic-R2", "2026-12-02")]}
    original = copy.deepcopy(data)
    first = MODULE.evaluate(data)
    assert data == original
    assert first == MODULE.evaluate(data)
    assert first["number_of_meeting_days"] == 2
    delta = math.log(0.5 / 0.6)
    assert first["comparisons"]["video_enhanced_minus_market"][
        "bootstrap_95pct_interval"
    ] == pytest.approx([delta, delta], abs=1e-6)


def test_cluster_resampling_preserves_whole_meetings():
    # Three identical races on day one and one on day two. Cluster draws
    # can only produce -1, 0, or 3; never independent-race mixtures.
    interval = MODULE._ci([-1.0, -1.0, -1.0, 3.0], clusters=["d1"] * 3 + ["d2"])
    assert interval == [-1.0, 3.0]


@pytest.mark.parametrize("repetitions", [0, 1, 20, -1, True, 2.5])
def test_invalid_bootstrap_configuration(repetitions):
    with pytest.raises(ValueError, match="repetitions"):
        MODULE._ci([1.0, 2.0], repetitions=repetitions)


def test_cluster_length_is_checked():
    with pytest.raises(ValueError, match="counts differ"):
        MODULE._ci([1.0, 2.0], clusters=["one"])


def test_tied_favorites_do_not_depend_on_runner_order():
    r = race()
    for forecast in r["predictions"].values():
        forecast["probabilities"] = dict.fromkeys(r["runner_ids"], 1 / 3)
    score = MODULE.score_race(r)
    assert score["market"]["top_pick_correct"] == pytest.approx(1 / 3)
    r["runner_ids"].reverse()
    assert MODULE.score_race(r) == score


def test_calibration_accounts_for_all_runners():
    bins = MODULE.evaluate({"races": [race()]})["models"]["market"]["calibration_bins"]
    assert sum(b["runner_count"] for b in bins) == 3
    assert bins[5]["mean_probability"] == 0.5
    assert bins[5]["win_frequency"] == 1
    assert bins[0]["mean_probability"] is None


@pytest.mark.parametrize("value", [0, 1, -0.1, 1.1, float("nan"), float("inf"), "0.5", True, None])
def test_invalid_probabilities(value):
    r = race()
    r["predictions"]["market"]["probabilities"]["synthetic-A"] = value
    with pytest.raises(ValueError, match="probability"):
        MODULE.score_race(r)


@pytest.mark.parametrize(
    "value", ["2026-12-01T11:00:00Z", "2026-12-01T11:01:00Z", "2026-12-01T10:55:00", "bad", None]
)
def test_invalid_forecast_times(value):
    r = race()
    r["predictions"]["market"]["timestamp_utc"] = value
    with pytest.raises(ValueError):
        MODULE.score_race(r)


@pytest.mark.parametrize("runners", [["a", "a"], ["a"], "abc", [1, 2], ["a", ""], None])
def test_bad_runner_fields(runners):
    r = race()
    r["runner_ids"] = runners
    with pytest.raises(ValueError, match="distinct runners"):
        MODULE.score_race(r)


@pytest.mark.parametrize(
    "mutation",
    [
        "winner",
        "missing_runner",
        "extra_runner",
        "sum",
        "missing_model",
        "missing_id",
        "date",
        "post",
    ],
)
def test_identity_and_completeness(mutation):
    r = race()
    probs = r["predictions"]["market"]["probabilities"]
    if mutation == "winner":
        r["winner_horse_id"] = "absent"
    elif mutation == "missing_runner":
        del probs["synthetic-C"]
    elif mutation == "extra_runner":
        probs["absent"] = 0.1
    elif mutation == "sum":
        probs["synthetic-A"] = 0.4
    elif mutation == "missing_model":
        del r["predictions"]["video_enhanced"]
    elif mutation == "missing_id":
        r["race_id"] = ""
    elif mutation == "date":
        r["race_date"] = "2026-12-02"
    else:
        r["post_time_utc"] = "2026-12-01T11:00:00"
    with pytest.raises(ValueError):
        MODULE.score_race(r)


def test_hong_kong_date_handles_utc_midnight_boundary():
    r = race(day="2026-12-02")
    r["post_time_utc"] = "2026-12-01T17:00:00Z"
    for forecast in r["predictions"].values():
        forecast["timestamp_utc"] = "2026-12-02T00:55:00+08:00"
    assert MODULE.score_race(r)["market"]["log_loss"] == pytest.approx(-math.log(0.5))


@pytest.mark.parametrize("key", ["training_cutoff_utc", "features_available_at_utc"])
def test_provenance_cannot_be_later_than_forecast(key):
    r = race()
    forecast = r["predictions"]["fundamental"]
    forecast[key] = "2026-12-01T10:56:00Z"
    with pytest.raises(ValueError, match=key):
        MODULE.score_race(r)
    forecast[key] = "2026-11-30T00:00:00Z"
    MODULE.score_race(r)


def test_duplicate_ids_rejected():
    with pytest.raises(ValueError, match="duplicate race IDs"):
        MODULE.evaluate({"races": [race(), race()]})


@pytest.mark.parametrize("data", [{"races": []}, {}, {"races": {}}, None])
def test_empty_or_invalid_input(data):
    with pytest.raises(ValueError, match="no scored races"):
        MODULE.evaluate(data)


def test_cli_outputs_valid_json(tmp_path):
    source = tmp_path / "synthetic_input.json"
    output = tmp_path / "synthetic_scores.json"
    source.write_text(json.dumps({"races": [race()]}), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(source), "--output", str(output)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == json.loads(output.read_text(encoding="utf-8"))
    assert json.loads(result.stdout)["number_of_races"] == 1
