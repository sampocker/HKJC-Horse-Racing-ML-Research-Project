"""Bounded HKJC upcoming-card collector for unattended GitHub Actions runs.

Never places bets or performs a historical backfill. It checks official fixtures,
entries and the live card. Cards are provisional and may change.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from selectolax.parser import HTMLParser

from hkjc.data.live.graphql import LiveClient
from hkjc.data.parse.fixtures import parse_fixture_meeting_days

BASE = "https://racing.hkjc.com/en-us/local/information"
HKT = ZoneInfo("Asia/Hong_Kong")
VENUES = {"ST": "SHA TIN", "HV": "HAPPY VALLEY"}


def normalized(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9]+", " ", text.upper())).strip()


def month_pairs(start: date, end: date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def fixture_dates(client: httpx.Client, today: date, end: date) -> list[date]:
    dates = set()
    for year, month in month_pairs(today, end):
        response = client.get(
            f"{BASE}/fixture", params={"calyear": year, "calmonth": f"{month:02}"}
        )
        response.raise_for_status()
        for day in parse_fixture_meeting_days(response.text):
            try:
                d = date(year, month, day)
            except ValueError:
                continue
            if today <= d <= end:
                dates.add(d)
    return sorted(dates)


def entries_venue_and_names(client: httpx.Client, day: date) -> tuple[str | None, str]:
    response = client.get(
        f"{BASE}/entries", params={"racedate": day.strftime("%Y/%m/%d")}
    )
    response.raise_for_status()
    text = " ".join(HTMLParser(response.text).root.text(separator=" ").split())
    pattern = (
        rf"RACE\s+MEETING\s*:\s*{day.day:02d}\s*/\s*{day.month:02d}"
        rf"\s*/\s*{day.year}\s+(HAPPY\s+VALLEY|SHA\s+TIN)"
    )
    match = re.search(pattern, text.upper())
    if not match:
        return None, text
    return ("HV" if "HAPPY" in match.group(1) else "ST"), text


def collect(now: datetime, lookahead: int = 10) -> dict:
    today = now.astimezone(HKT).date()
    end = today + timedelta(days=lookahead)
    report = {
        "checked_at_hkt": now.astimezone(HKT).isoformat(timespec="seconds"),
        "window_start": today.isoformat(),
        "window_end": end.isoformat(),
        "status": "no_published_card",
        "fixtures": [],
        "meetings": [],
        "notes": [],
    }
    with httpx.Client(
        timeout=25, follow_redirects=True,
        headers={"User-Agent": "HKJC research card collector / personal non-commercial research"},
    ) as client:
        dates = fixture_dates(client, today, end)
        report["fixtures"] = [d.isoformat() for d in dates]
        if not dates:
            report["notes"].append(
                "No upcoming fixture dates found in this window; check official calendar."
            )
        with LiveClient() as live:
            for day in dates[:4]:
                try:
                    venue, entries_text = entries_venue_and_names(client, day)
                    if venue is None:
                        report["notes"].append(
                            f"{day}: entries not yet published or meeting heading unavailable"
                        )
                        continue
                    card = live.card(day, venue)
                    if card is None or not card.races:
                        report["notes"].append(f"{day} {venue}: GraphQL card not yet available")
                        continue
                    horses = [
                        r.name_en for race in card.races for r in race.runners
                        if r.saddle is not None and r.name_en
                    ]
                    if not horses:
                        report["notes"].append(f"{day} {venue}: no declared runners")
                        continue
                    # GraphQL may silently return another meeting. Cross-check the runners
                    # against the official entries page before accepting the card.
                    entries_norm = f" {normalized(entries_text)} "
                    matched = sum(
                        f" {normalized(name)} " in entries_norm for name in horses
                    )
                    fraction = matched / len(horses)
                    if matched < 8 or fraction < .65:
                        report["notes"].append(
                            f"{day} {venue}: rejected possible GraphQL fallback "
                            f"({matched}/{len(horses)} names match official entries)"
                        )
                        continue
                    report["meetings"].append({
                        "date": day.isoformat(), "venue": venue,
                        "venue_name": VENUES[venue], "meeting_status": card.status,
                        "race_count": len(card.races),
                        "runner_count": len(horses),
                        "entries_match_count": matched,
                        "entries_match_fraction": round(fraction, 3),
                        "races": [
                            race.model_dump(mode="json") for race in card.races
                        ],
                    })
                except (httpx.HTTPError, ValueError, KeyError) as exc:
                    report["notes"].append(
                        f"{day}: {type(exc).__name__}: {exc}"
                    )
    if report["meetings"]:
        report["status"] = "card_available"
    return report


def markdown(report: dict) -> str:
    lines = [
        "# HKJC upcoming race cards", "",
        f"Checked: {report['checked_at_hkt']} (Hong Kong)",
        f"Status: **{report['status']}**", "",
        f"Fixture dates in range: {', '.join(report['fixtures']) or 'none'}", "",
    ]
    for meet in report["meetings"]:
        lines += [
            f"## {meet['date']} — {meet['venue_name']}", "",
            f"Races: {meet['race_count']}; declared runners: {meet['runner_count']}; "
            f"entries cross-check: {meet['entries_match_fraction']:.0%}", "",
        ]
        for race in meet["races"]:
            lines.extend([
                f"### Race {race['race_no']}", "",
                "| No. | Horse | Draw | Jockey | Trainer | Rating | Weight | Status |",
                "|---:|---|---:|---|---|---:|---:|---|",
            ])
            for r in race["runners"]:
                if r.get("saddle") is not None:
                    vals = [
                        r.get("saddle"), r.get("name_en"), r.get("draw"),
                        r.get("jockey_name"), r.get("trainer_name"),
                        r.get("current_rating"), r.get("handicap_weight"),
                        r.get("status"),
                    ]
                    lines.append(
                        "| " + " | ".join(
                            str(v if v is not None else "").replace("|", "/")
                            for v in vals
                        ) + " |"
                    )
            lines.append("")
    if report["notes"]:
        lines += ["## Checks and limitations", ""]
        lines += [f"- {n}" for n in report["notes"]]
        lines.append("")
    lines += [
        "Data are provisional and can change with declarations, scratches and cancellations.",
        "This is race-card collection only; **no historical dossiers, probabilities, picks, or wagers** are generated.", "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lookahead", type=int, default=10)
    parser.add_argument("--output", type=Path, default=Path("reports/hkjc"))
    args = parser.parse_args()
    if not 1 <= args.lookahead <= 14:
        parser.error("lookahead must be between 1 and 14 days")
    result = collect(datetime.now(HKT), args.lookahead)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "latest.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (args.output / "latest.md").write_text(
        markdown(result), encoding="utf-8"
    )
    print(json.dumps(
        {k: v for k, v in result.items() if k != "meetings"}, indent=2
    ))
    print(f"Saved {len(result['meetings'])} verified card(s).")


if __name__ == "__main__":
    main()
