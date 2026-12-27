"""Fail-closed research snapshots of raw WIN/PLA GraphQL responses.

This offline validator does not fetch odds or certify a supplied declaration.
Callers must independently verify the official declared saddle/horse mapping.
Pool identity conventions are deliberately restrictive and need a local live
meeting check before this can be connected to the race-day pipeline.
Displayed odds are preserved without assuming a gross/net convention or
converting PLACE odds into WIN probabilities.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4


def _moment(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timezone-aware ISO timestamp required")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("timezone-aware ISO timestamp required")
    return result.astimezone(UTC)


def validate_snapshot(
    raw_body: bytes,
    declaration: dict,
    *,
    requested_at_utc: str,
    collected_at_utc: str,
    post_time_utc: str,
    max_age_seconds: float = 300,
) -> dict:
    """Validate both pools and join saddle numbers to independently verified IDs.

    declaration: race_date (HK date), venue (ST/HV), race_no, data_stage
    ('declared'), source_url, verified_at_utc, and runners containing positive
    integer saddle, unique horse_id, and status ('declared'/'scratched').
    Unknown/standby statuses and any stale, closed or mismatched pool reject
    the entire response. No partial field is silently normalized.
    """
    from zoneinfo import ZoneInfo

    if declaration.get("data_stage") != "declared":
        raise ValueError("independently verified declarations required; nominations rejected")
    day = date.fromisoformat(declaration["race_date"])
    venue, race_no = declaration["venue"], declaration["race_no"]
    if venue not in ("ST", "HV") or type(race_no) is not int or not 1 <= race_no <= 14:
        raise ValueError("invalid local meeting/race identity")
    if not isinstance(declaration.get("source_url"), str) or not declaration["source_url"]:
        raise ValueError("declaration source required")
    verified = _moment(declaration["verified_at_utc"])
    requested, collected = _moment(requested_at_utc), _moment(collected_at_utc)
    post = _moment(post_time_utc)
    if not verified <= requested <= collected < post:
        raise ValueError("declaration/request/collection/post chronology invalid")
    if day != post.astimezone(ZoneInfo("Asia/Hong_Kong")).date():
        raise ValueError("post date does not match Hong Kong meeting date")
    if not math.isfinite(max_age_seconds) or max_age_seconds <= 0:
        raise ValueError("positive finite maximum source age required")

    field = {}
    horses = set()
    for runner in declaration["runners"]:
        saddle, horse = runner["saddle"], runner["horse_id"]
        if type(saddle) is not int or saddle <= 0 or saddle in field:
            raise ValueError("invalid or duplicate saddle")
        if not isinstance(horse, str) or not horse or horse in horses:
            raise ValueError("invalid or duplicate horse identity")
        if runner["status"] not in ("declared", "scratched"):
            raise ValueError("unverified runner status")
        field[saddle] = runner
        horses.add(horse)
    active = {s for s, r in field.items() if r["status"] == "declared"}
    if len(active) < 2:
        raise ValueError("at least two declared active runners required")

    body = raw_body.decode("utf-8")
    payload = json.loads(body)
    if payload.get("errors"):
        raise ValueError("GraphQL errors in raw response")
    meetings = (payload.get("data") or {}).get("raceMeetings") or []
    if len(meetings) != 1:
        raise ValueError("exactly one returned meeting required")
    pools = meetings[0].get("pmPools") or []
    if len(pools) != 2 or {p.get("oddsType") for p in pools} != {"WIN", "PLA"}:
        raise ValueError("exactly one WIN and one PLA pool required")

    validated = {}
    for pool in pools:
        pool_type = pool["oddsType"]
        if pool.get("status") != "START_SELL" or pool.get("sellStatus") != "START_SELL":
            raise ValueError("pool is not verified open live odds")
        expected_id = f"{day:%Y%m%d}{venue}{pool_type}{race_no}"
        if pool.get("id") != expected_id:
            raise ValueError("pool identity differs from requested local race")
        if (pool.get("leg") or {}).get("races") != [race_no]:
            raise ValueError("pool leg differs from requested race")
        source_text = pool.get("lastUpdateTime")
        source = _moment(source_text)
        age = (collected - source).total_seconds()
        if not 0 <= age <= max_age_seconds:
            raise ValueError("stale or future source timestamp")
        seen = set()
        values = []
        for node in pool.get("oddsNodes") or []:
            combination = node.get("combString")
            if (
                not isinstance(combination, str)
                or not combination.isascii()
                or not combination.isdigit()
            ):
                raise ValueError("single-runner saddle combination required")
            saddle = int(combination)
            if saddle in seen or saddle not in field:
                raise ValueError("duplicate or unknown odds saddle")
            seen.add(saddle)
            runner = field[saddle]
            displayed = node.get("oddsValue")
            if runner["status"] == "scratched":
                if displayed != "SCR":
                    raise ValueError("scratched runner still carries numeric odds")
                value = None
            else:
                if not isinstance(displayed, str):
                    raise ValueError("displayed odds must be a source string")
                try:
                    value = float(displayed)
                except ValueError as exc:
                    raise ValueError("active runner lacks usable odds; recheck scratches") from exc
                if not math.isfinite(value) or value <= 0:
                    raise ValueError("positive finite displayed odds required")
            values.append(
                {
                    "saddle": saddle,
                    "horse_id": runner["horse_id"],
                    "status": runner["status"],
                    "displayed_odds_raw": displayed,
                    "displayed_odds_value": value,
                }
            )
        if not active <= seen:
            raise ValueError("incomplete active odds field")
        validated[pool_type] = {
            "pool_id": pool["id"],
            "source_timestamp": source_text,
            "source_timestamp_utc": source.isoformat(),
            "source_age_seconds": age,
            "status": pool["status"],
            "sell_status": pool["sellStatus"],
            "runners": sorted(values, key=lambda r: r["saddle"]),
        }
    return {
        "schema_version": 1,
        "race_id": f"{day.isoformat()}_{venue}_R{race_no}",
        "race_date": day.isoformat(),
        "venue": venue,
        "race_no": race_no,
        "requested_at_utc": requested.isoformat(),
        "collected_at_utc": collected.isoformat(),
        "post_time_utc": post.isoformat(),
        "declaration": json.loads(json.dumps(declaration, allow_nan=False)),
        "odds_kind": "pre_race_live_display",
        "odds_convention": "unverified",
        "market_probabilities": None,
        "pools": validated,
        "raw_body_utf8": body,
        "raw_body_sha256": hashlib.sha256(raw_body).hexdigest(),
        "limitations": "Caller must verify declaration provenance and odds convention. "
        "Pool ID format and open states still need local live validation.",
    }


def archive_snapshot(snapshot: dict, root: Path) -> Path:
    """Save a new unique record exclusively; never overwrite older observations."""
    body = snapshot["raw_body_utf8"].encode("utf-8")
    if hashlib.sha256(body).hexdigest() != snapshot["raw_body_sha256"]:
        raise ValueError("raw source body checksum mismatch")
    # Generate names locally; never use caller-supplied IDs as filesystem paths.
    stamp = _moment(snapshot["collected_at_utc"]).strftime("%Y%m%dT%H%M%S%fZ")
    payload = json.dumps(snapshot, indent=2, allow_nan=False) + "\n"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{stamp}_{uuid4().hex}.json"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    return path
