"""Synthetic local pools test rejection paths; these are not captured live odds."""

import hashlib
import json
from pathlib import Path

import pytest

from hkjc.research.odds_snapshot import archive_snapshot, validate_snapshot


def declaration():
    return {
        "race_date": "2026-12-29",
        "venue": "HV",
        "race_no": 1,
        "data_stage": "declared",
        "source_url": "https://example.invalid/synthetic-card",
        "verified_at_utc": "2026-12-29T10:50:00Z",
        "runners": [
            {"saddle": 1, "horse_id": "synthetic-A", "status": "declared"},
            {"saddle": 2, "horse_id": "synthetic-B", "status": "declared"},
            {"saddle": 3, "horse_id": "synthetic-C", "status": "scratched"},
        ],
    }


def payload():
    return {
        "data": {
            "raceMeetings": [
                {
                    "pmPools": [
                        {
                            "id": f"20261229HV{kind}1",
                            "oddsType": kind,
                            "status": "START_SELL",
                            "sellStatus": "START_SELL",
                            "lastUpdateTime": "2026-12-29T18:55:00+08:00",
                            "leg": {"races": [1]},
                            "oddsNodes": [
                                {"combString": "01", "oddsValue": odds[0]},
                                {"combString": "02", "oddsValue": odds[1]},
                                {"combString": "03", "oddsValue": "SCR"},
                            ],
                        }
                        for kind, odds in [("WIN", ["2.0", "3.0"]), ("PLA", ["1.2", "1.4"])]
                    ]
                }
            ]
        }
    }


def validate(raw=None, card=None, **kwargs):
    return validate_snapshot(
        json.dumps(raw if raw is not None else payload()).encode(),
        declaration() if card is None else card,
        requested_at_utc="2026-12-29T10:55:01Z",
        collected_at_utc="2026-12-29T10:55:02Z",
        post_time_utc="2026-12-29T11:00:00Z",
        **kwargs,
    )


def test_full_snapshot_preserves_both_timestamps_pool_types_and_raw_bytes():
    result = validate()
    assert result["race_id"] == "2026-12-29_HV_R1"
    assert result["pools"]["WIN"]["source_timestamp"] == "2026-12-29T18:55:00+08:00"
    assert result["pools"]["WIN"]["source_age_seconds"] == 2
    assert result["collected_at_utc"] == "2026-12-29T10:55:02+00:00"
    assert result["pools"]["WIN"]["runners"][0]["horse_id"] == "synthetic-A"
    assert result["pools"]["PLA"]["runners"][0]["displayed_odds_value"] == 1.2
    assert result["pools"]["WIN"]["runners"][2]["displayed_odds_value"] is None
    assert result["market_probabilities"] is None
    assert result["odds_convention"] == "unverified"
    assert json.loads(result["raw_body_utf8"]) == payload()
    assert hashlib.sha256(result["raw_body_utf8"].encode()).hexdigest() == result["raw_body_sha256"]


@pytest.mark.parametrize(
    "pool_id", ["20260620S5WIN1", "20261229STWIN1", "20261229HVWIN2", "20261230HVWIN1", None]
)
def test_wrong_meeting_pool_or_race_rejected(pool_id):
    data = payload()
    data["data"]["raceMeetings"][0]["pmPools"][0]["id"] = pool_id
    with pytest.raises(ValueError, match="pool identity"):
        validate(data)


@pytest.mark.parametrize(
    "mutation",
    [
        "leg",
        "closed",
        "initial",
        "sell_closed",
        "stale",
        "future",
        "duplicate_saddle",
        "unknown_saddle",
        "missing_runner",
        "scratch",
        "invalid_odds",
        "nan",
        "missing_pool",
    ],
)
def test_pool_integrity_rejections(mutation):
    data = payload()
    pools = data["data"]["raceMeetings"][0]["pmPools"]
    pool = pools[0]
    if mutation == "leg":
        pool["leg"]["races"] = [2]
    elif mutation == "closed":
        pool["status"] = "CLOSED"
    elif mutation == "initial":
        pool["status"] = "INITIAL"
        pool["lastUpdateTime"] = None
    elif mutation == "sell_closed":
        pool["sellStatus"] = "STOP_SELL"
    elif mutation == "stale":
        pool["lastUpdateTime"] = "2026-12-29T10:40:00Z"
    elif mutation == "future":
        pool["lastUpdateTime"] = "2026-12-29T10:56:00Z"
    elif mutation == "duplicate_saddle":
        pool["oddsNodes"].append(pool["oddsNodes"][0])
    elif mutation == "unknown_saddle":
        pool["oddsNodes"][0]["combString"] = "04"
    elif mutation == "missing_runner":
        pool["oddsNodes"].pop(0)
    elif mutation == "scratch":
        pool["oddsNodes"][1]["oddsValue"] = "SCR"
    elif mutation == "invalid_odds":
        pool["oddsNodes"][0]["oddsValue"] = "0"
    elif mutation == "nan":
        pool["oddsNodes"][0]["oddsValue"] = "NaN"
    else:
        pools.pop()
    with pytest.raises(ValueError):
        validate(data)


@pytest.mark.parametrize(
    "mutation",
    [
        "nominations",
        "duplicate_horse",
        "duplicate_saddle",
        "standby",
        "future_verification",
        "wrong_hk_date",
    ],
)
def test_declaration_integrity(mutation):
    card = declaration()
    if mutation == "nominations":
        card["data_stage"] = "nominations"
    elif mutation == "duplicate_horse":
        card["runners"][1]["horse_id"] = "synthetic-A"
    elif mutation == "duplicate_saddle":
        card["runners"][1]["saddle"] = 1
    elif mutation == "standby":
        card["runners"][0]["status"] = "standby"
    elif mutation == "future_verification":
        card["verified_at_utc"] = "2026-12-29T10:55:02Z"
    else:
        card["race_date"] = "2026-12-30"
    with pytest.raises(ValueError):
        validate(card=card)


def test_post_race_collection_rejected():
    with pytest.raises(ValueError, match="chronology"):
        validate_snapshot(
            json.dumps(payload()).encode(),
            declaration(),
            requested_at_utc="2026-12-29T11:00:00Z",
            collected_at_utc="2026-12-29T11:00:01Z",
            post_time_utc="2026-12-29T11:00:00Z",
        )


def test_original_s5_fixture_cannot_be_used_for_a_local_meeting():
    path = Path(__file__).resolve().parents[1] / "fixtures/hkjc/graphql_odds_S5_live.json"
    with pytest.raises(ValueError, match="pool identity"):
        validate(json.loads(path.read_text(encoding="utf-8")))


def test_archive_is_unique_and_retains_original_text(tmp_path):
    record = validate()
    first = archive_snapshot(record, tmp_path)
    before = first.read_bytes()
    second = archive_snapshot(record, tmp_path)
    assert first != second
    assert first.read_bytes() == before
    assert json.loads(second.read_text())["raw_body_utf8"] == record["raw_body_utf8"]
    record["raw_body_utf8"] += " "
    with pytest.raises(ValueError, match="checksum"):
        archive_snapshot(record, tmp_path)
