# HKJC automated research pipeline

## Working now (live tested 2026-12-26)
- Actions checks official Hong Kong race fixtures twice daily at 00:17 and 08:17 UTC (08:17 and 16:17 Hong Kong time). It handles unusual/holiday meeting dates.
- `reports/hkjc/latest_nominations.md` and `.json` contain official **nominations**, grouped by HKJC's preliminary race groups. Reserves are labeled separately. **These are not declared runners.**
- `reports/hkjc/horse_forms/HK_YYYY_CODE.json` stores each nominated horse's official HKJC profile, current bio and dated historical runs. Only the nearest meeting is enriched, up to **55 newly fetched profiles per run**. Horses without past runs legitimately have no form file.
- `reports/hkjc/latest.md` and `.json` contain **verified declared card data when the HKJC feed supplies it**; possible GraphQL wrong-meeting fallbacks are rejected by comparing runner names against official entries.
- `reports/hkjc/latest_packet.md` and `.json` combine the nearest meeting with available history. The packet says `NOMINATIONS_ONLY` until a genuine declared card has been verified, then `DECLARED_CARD_VERIFIED`.
- Historical profiles in the packet are **filtered to dates preceding the target meeting**, to prevent accidental use of future results.

## Do not confuse stages
1. **Fixture listed** = meeting planned, not confirmed.
2. **Nominations available** = intended horses, not final fields. Saddle, jockey, draw and scratch details may be unavailable. No final handicapping picks.
3. **Verified declared card** = individual runners, draws and jockey details validated against official entries. Verify again near post time for late scratches.
4. **Historical profile** = individual runs and current bio; does **not** yet include the complete stewards' reports, all sectionals and historical full-field race datasets for every past start.
5. **Racing Expert analysis** = a separate ChatGPT plugin/Work step, **not automatically launched by GitHub Actions**. The packet is prepared, but no unattended AI analysis is currently enabled. Avoid granting the GitHub runner paid LLM API keys without explicit budget approval.

## Viewing and analysis
- Open the latest packet: https://github.com/sampocker/HKJC-Horse-Racing-ML-Research-Project/blob/main/reports/hkjc/latest_packet.md
- In ChatGPT with the connected GitHub plugin, ask: "Read the latest HKJC racing packet from my GitHub repository. Use Racing Expert methodology and the declared-card stage only for final selections. Distinguish nominations, verified fields and missing information. Don't place bets."
- Actions may be manually triggered with Actions → HKJC upcoming race cards → Run workflow.
- No manual Codespace terminal work is required for scheduled checks.

## Runtime and billing
- One GitHub-hosted Ubuntu job per check; **maximum five minutes per job**, ~2 jobs/day. Does not use Codespaces.
- For the public repository, standard GitHub-hosted runners are ordinarily included without an Actions fee, subject to GitHub policies and billing settings.
- Keep the GitHub $0 budgets and stop-usage settings already configured.
- Check the Actions run page if the stored report becomes stale, or disable the workflow there.

## Unfinished
- Continue monitoring until the declared card is published; verify a complete field and re-check near post time for late changes.
- Expand historical records to include sectional figures, official comments, and incident reports.
- Unattended ChatGPT handicapping was attempted but its new scheduled task was rejected because the account's five-task quota is full. No existing task was modified. An additional slot or another approved mechanism is required.
- Betting remains disabled.
