"""Build a single research packet from verified card, nominations and dated horse form.

This is a source-data packet, not a handicapping model and not an automated
Racing Expert call. An unverified card cannot become a selections report.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path


ROOT = Path("reports/hkjc")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def historical(hid: str | None, before: str) -> dict | None:
    if not hid:
        return None
    path = ROOT / "horse_forms" / f"{hid}.json"
    if not path.exists():
        return None
    obj = load(path)
    form = obj.get("profile", {}).get("form") or []
    older = [
        run for run in form
        if run.get("run_date") and str(run["run_date"]) < before
    ]
    older.sort(key=lambda x: str(x["run_date"]), reverse=True)
    return {
        "horse_id": hid,
        "source_url": obj.get("source_url"),
        "retrieved_on_hkt": obj.get("retrieved_on_hkt"),
        "bio": {k: v for k, v in (obj.get("profile") or {}).items() if k != "form"},
        "total_prior_starts_in_profile": len(older),
        "recent_form": older[:12],
    }


def main() -> None:
    declared = load(ROOT / "latest.json")
    nominees = load(ROOT / "latest_nominations.json")
    use_declared = declared.get("status") == "card_available" and declared.get("meetings")
    source = declared if use_declared else nominees
    meetings = source.get("meetings") or []
    stage = "DECLARED_CARD_VERIFIED" if use_declared else (
        "NOMINATIONS_ONLY" if meetings else "NO_VERIFIED_MEETING"
    )
    packet = {
        "status": stage,
        "source_checked_at_hkt": source.get("checked_at_hkt"),
        "notes": [
            "This packet does not place bets or calculate picks.",
            "Nomination groups are NOT declared race fields; do not make final selections.",
            "Historical form is filtered to dates before the target meeting to prevent leakage.",
        ],
        "meetings": [],
    }
    lines = ["# HKJC handicapping research packet", "",
             f"**Status: {stage}**", "",
             "This is a data handoff, not a prediction or a verified Racing Expert analysis.", ""]
    for meeting in meetings[:1]:
        date_str = meeting["date"]
        mout = {"date": date_str, "venue": meeting["venue"], "races": []}
        lines += [f"## {date_str} — {meeting['venue_name']}", ""]
        if use_declared:
            races = [
                {"race_no": r["race_no"], "runners": [
                    {"horse_id": x.get("horse_id"), "name": x.get("name_en"),
                     "saddle": x.get("saddle"), "draw": x.get("draw"),
                     "jockey": x.get("jockey_name"), "trainer": x.get("trainer_name"),
                     "rating": x.get("current_rating"), "weight": x.get("handicap_weight"),
                     "status": x.get("status"), "current_win_odds": x.get("win_odds")}
                    for x in r["runners"] if x.get("saddle") is not None
                ]}
                for r in meeting["races"]
            ]
        else:
            races = [
                {"race_no": g["group_no"], "runners": [
                    {"horse_id": x["horse_id"], "name": x["name"], "saddle": None,
                     "draw": None, "jockey": None, "trainer": x["trainer"],
                     "rating": x["rating"], "weight": x["weight_lbs"],
                     "status": "nominated", "current_win_odds": None}
                    for x in g["nominated"]
                ]}
                for g in meeting["groups"]
            ]
        filled = 0
        total = 0
        for r in races:
            lines += [f"### {'Race' if use_declared else 'Nomination group'} {r['race_no']}", ""]
            rr = {"race_no": r["race_no"], "runners": []}
            for runner in r["runners"]:
                total += 1
                h = historical(runner.get("horse_id"), date_str)
                if h:
                    filled += 1
                rr["runners"].append({**runner, "historical": h})
                title = runner.get("name") or runner.get("horse_id") or "Unknown"
                lines += [f"**{runner.get('saddle') or '–'}. {title}**", "",
                          f"Draw: {runner.get('draw') or 'not declared'}; "
                          f"Jockey: {runner.get('jockey') or 'not declared'}; "
                          f"Rating: {runner.get('rating')}; "
                          f"Weight: {runner.get('weight')}", ""]
                if not h:
                    lines += ["Historical profile: **missing**", ""]
                    continue
                lines += [f"Historical form: {h['total_prior_starts_in_profile']} past runs; "
                          f"last retrieved {h['retrieved_on_hkt']}", ""]
                lines += ["| Date | Course | Dist. | Draw | Finish | Odds | Rating |",
                          "|---|---|---:|---:|---:|---:|---:|"]
                for f in h["recent_form"][:8]:
                    lines.append("| " + " | ".join(str(z if z is not None else "") for z in [
                        f.get("run_date"), f.get("venue"), f.get("distance_m"),
                        f.get("draw"), f.get("finish_pos_raw"),
                        f.get("win_odds"), f.get("rating")
                    ]) + " |")
                lines.append("")
            mout["races"].append(rr)
        mout["profile_coverage"] = {"horses_with_history": filled, "total_runners": total}
        packet["meetings"].append(mout)
        lines += [f"Historical-form coverage: {filled}/{total}", ""]
    if stage != "DECLARED_CARD_VERIFIED":
        lines += ["## Important", "",
                  "The official field has not yet been verified. "
                  "Do not make final race-by-race betting selections from nominations.", ""]
    lines += ["## Racing Expert analysis requirements", "",
              "Use the Racing Expert reference methodology. Separate verified source data "
              "from assumptions. Assess pace, class, draw, weight, recent form and value "
              "only when current odds are available. Provide primary/alternate contenders, "
              "confidence and missing-data warnings. Never claim a measured model edge "
              "without calibration or a backtest. Do not place wagers.", ""]
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "latest_packet.json").write_text(
        json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (ROOT / "latest_packet.md").write_text("\n".join(lines), encoding="utf-8")
    print("Packet stage:", stage)
    for m in packet["meetings"]:
        print("Historical coverage:", m["profile_coverage"])


if __name__ == "__main__":
    main()
