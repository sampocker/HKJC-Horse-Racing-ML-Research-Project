"""Collect HKJC nominations and past form without mistaking entries for a final racecard.

Uses official HTML entries and horse profiles. Nominated horses may not be declared
runners. The race-card pipeline separately verifies declarations.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import httpx
from selectolax.parser import HTMLParser

from hkjc.data.parse.profiles import parse_horse_profile
from fetch_upcoming import BASE, VENUES, entries_venue_and_names, fixture_dates

HKT = ZoneInfo("Asia/Hong_Kong")
HORSE_ID = re.compile(r"^HK_\d{4}_[A-Z]\d{3}$")


def as_int(value: str) -> int | None:
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def text(node) -> str:
    return " ".join(node.text(separator=" ").split()) if node is not None else ""


def parse_entry_table(table, race_no: int, reserve: bool) -> list[dict]:
    horses = []
    for row in table.css("tr")[1:]:
        cells = row.css("td")
        if len(cells) < 7:
            continue
        a = next(
            (a for a in row.css("a[href]") if "horseid=" in (a.attributes.get("href") or "").lower()),
            None,
        )
        if a is None:
            continue
        name_brand = text(a)
        m = re.match(r"^(.*?)\s*\(([A-Z]\d{3})\)$", name_brand)
        if not m:
            continue
        params = parse_qs(urlparse(a.attributes["href"]).query)
        horse_id = (params.get("horseid") or params.get("HorseId") or [None])[0]
        if not horse_id or not HORSE_ID.fullmatch(horse_id):
            continue
        # Reserved rows prepend an index; nominal rows do not.
        shift = 1 if reserve else 0
        if len(cells) < 8 + shift:
            continue
        horses.append({
            "race_group": race_no,
            "category": "reserve" if reserve else "nominated",
            "reserve_order": as_int(text(cells[0])) if reserve else None,
            "name": m.group(1),
            "brand": m.group(2),
            "horse_id": horse_id,
            "trainer": text(cells[1 + shift]),
            "weight_lbs": as_int(text(cells[2 + shift])),
            "rating": as_int(text(cells[4 + shift])),
            "rating_change": text(cells[5 + shift]),
            "trainer_priority": text(cells[6 + shift]),
            "remarks": text(cells[7 + shift]),
        })
    return horses


def parse_nominations(html: str, expected_day: date, expected_venue: str) -> list[dict]:
    tree = HTMLParser(html)
    # The heading is validated before passing HTML to this function.
    tables = tree.css("table.section_table")
    groups: list[dict] = []
    for table in tables:
        classes = (table.attributes.get("class") or "").split()
        is_reserve = "loc_reserved" in classes
        if "loc" not in classes and not is_reserve:
            continue
        if not is_reserve:
            groups.append({
                "group_no": len(groups) + 1,
                "nominated": [],
                "reserves": [],
            })
        if not groups:
            continue
        key = "reserves" if is_reserve else "nominated"
        groups[-1][key] = parse_entry_table(table, len(groups), is_reserve)
    return [g for g in groups if g["nominated"]]


def collect(lookahead: int, max_profiles: int, output: Path) -> dict:
    today = datetime.now(HKT).date()
    end = today + timedelta(days=lookahead)
    report = {
        "checked_at_hkt": datetime.now(HKT).isoformat(timespec="seconds"),
        "status": "no_nominations",
        "data_stage": "NOMINATIONS_NOT_DECLARED_RUNNERS",
        "meetings": [],
        "notes": [],
    }
    output.mkdir(parents=True, exist_ok=True)
    forms = output / "horse_forms"
    forms.mkdir(exist_ok=True)
    pending: dict[str, str] = {}
    with httpx.Client(
        timeout=25, follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 HKJC personal research"},
    ) as client:
        dates = fixture_dates(client, today, end)
        for day in dates[:3]:
            try:
                venue, _ = entries_venue_and_names(client, day)
                if not venue:
                    report["notes"].append(f"{day}: nominations not yet published")
                    continue
                url = f"{BASE}/entries"
                response = client.get(url, params={
                    "racedate": day.strftime("%Y/%m/%d"),
                    "Racecourse": venue, "View": "All",
                })
                response.raise_for_status()
                groups = parse_nominations(response.text, day, venue)
                if not groups:
                    report["notes"].append(f"{day} {venue}: nominations tables unavailable")
                    continue
                meeting = {
                    "date": day.isoformat(), "venue": venue, "venue_name": VENUES[venue],
                    "data_stage": "nominations", "race_group_count": len(groups),
                    "groups": groups,
                    "source_url": str(response.url),
                }
                report["meetings"].append(meeting)
                # Enrich only the NEAREST meeting, rather than all future nominees.
                if len(report["meetings"]) == 1:
                    for group in groups:
                        for horse in group["nominated"]:
                            pending[horse["horse_id"]] = horse["name"]
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                report["notes"].append(f"{day}: {type(exc).__name__}: {exc}")

        if report["meetings"]:
            report["status"] = "nominations_available"

        fetched = 0
        cached = 0
        failures = 0
        for hid, name in pending.items():
            path = forms / f"{hid}.json"
            if path.exists():
                try:
                    saved = json.loads(path.read_text(encoding="utf-8"))
                    if saved.get("retrieved_on_hkt") == today.isoformat():
                        cached += 1
                        continue
                except (ValueError, OSError):
                    pass
            if fetched >= max_profiles:
                break
            try:
                response = client.get(f"{BASE}/horse", params={"horseid": hid})
                response.raise_for_status()
                prof = parse_horse_profile(response.text, hid, as_of=today)
                if not prof.form:
                    report["notes"].append(f"Historical form not available for {name} ({hid})")
                    failures += 1
                    continue
                valid = [f for f in prof.form if f.run_date and f.run_date < today]
                entry = {
                    "retrieved_on_hkt": today.isoformat(),
                    "source_url": str(response.url),
                    "horse_id": hid,
                    "name_from_entries": name,
                    "profile": {
                        **prof.model_dump(mode="json"),
                        "form": [f.model_dump(mode="json") for f in valid],
                    },
                    "past_runs": len(valid),
                    "data_stage": "historical_profile",
                }
                path.write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                fetched += 1
                time.sleep(0.25)
            except (httpx.HTTPError, ValueError) as exc:
                failures += 1
                report["notes"].append(f"{hid}: profile fetch failed: {type(exc).__name__}")
        report["forms"] = {
            "unique_nearest_meeting_nominees": len(pending),
            "fetched_this_run": fetched,
            "already_fetched_today": cached,
            "failed_this_run": failures,
            "max_new_profiles_per_run": max_profiles,
            "profiles_present": sum((forms / f"{hid}.json").exists() for hid in pending),
        }
    return report


def markdown(report: dict) -> str:
    lines = [
        "# HKJC official nominations and horse history", "",
        "**NOT A DECLARED RACE CARD.** Entries may be withdrawn, moved or left out. "
        "No saddle numbers, jockeys or draws are verified here.", "",
        f"Checked (Hong Kong): {report['checked_at_hkt']}", "",
    ]
    for m in report["meetings"]:
        lines += [f"## {m['date']} — {m['venue_name']}", "",
                  f"Official nomination groups: {m['race_group_count']}", "",
                  f"Source: {m['source_url']}", ""]
        for group in m["groups"]:
            lines += [f"### Nomination group {group['group_no']}", "",
                      "| Horse | Brand | Trainer | Weight | Rating | Priority |",
                      "|---|---|---|---:|---:|---|"]
            for h in group["nominated"]:
                lines.append(
                    f"| {h['name']} | {h['brand']} | {h['trainer']} | "
                    f"{h['weight_lbs'] or ''} | {h['rating'] or ''} | "
                    f"{h['trainer_priority']} |"
                )
            lines += ["", f"Reserves: {', '.join(r['name'] for r in group['reserves']) or 'None listed'}", ""]
    forms = report.get("forms", {})
    lines += ["## Historical-form coverage", "",
              f"Nearest-meeting nominees: {forms.get('unique_nearest_meeting_nominees', 0)}",
              f"Profiles saved: {forms.get('profiles_present', 0)}",
              f"Newly fetched: {forms.get('fetched_this_run', 0)}", "",
              "Individual profile JSON files are stored in reports/hkjc/horse_forms/.",
              "Historical form and nominations are for research only. Wait for official declarations before final selections.", ""]
    if report["notes"]:
        lines += ["## Collection notes", ""] + [f"- {x}" for x in report["notes"]] + [""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lookahead", type=int, default=10)
    parser.add_argument("--max-profiles", type=int, default=55)
    parser.add_argument("--output", type=Path, default=Path("reports/hkjc"))
    args = parser.parse_args()
    if not 1 <= args.lookahead <= 14 or not 0 <= args.max_profiles <= 100:
        parser.error("lookahead must be 1..14 and max-profiles 0..100")
    result = collect(args.lookahead, args.max_profiles, args.output)
    (args.output / "latest_nominations.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (args.output / "latest_nominations.md").write_text(
        markdown(result), encoding="utf-8"
    )
    print(f"Meetings with nominations: {len(result['meetings'])}; form coverage: {result['forms']}")
    for note in result["notes"][:15]:
        print("NOTE:", note)


if __name__ == "__main__":
    main()
