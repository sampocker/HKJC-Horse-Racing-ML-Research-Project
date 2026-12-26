# Automated HKJC upcoming-card checks

## Status and limitations
- GitHub Actions runs a lightweight check twice daily at 05:17 and 17:17 UTC. Hong Kong is UTC+8; the schedule is in UTC, not US Eastern time.
- You may also start it manually in Actions > HKJC upcoming race cards > Run workflow.
- The script checks an official upcoming fixture window, verifies the date/venue on HKJC's official entries page, then compares declared runner names to the public GraphQL card to reject wrong-meeting fallbacks.
- The output is [latest.md](../../reports/hkjc/latest.md) (readable) and [latest.json](../../reports/hkjc/latest.json) (structured). Git history keeps earlier versions.
- A status of `no_published_card` means no card was verified. It does NOT mean there is no upcoming race meeting; inspect `fixtures` and `notes`.
- When a verified card is found, `card_available` appears with race/runner data. These data are provisional; late changes and scratches need another check.
- The action has a five-minute maximum runtime and checks at most four upcoming fixtures per execution.
- **This job does not download all historical horse-form records, build complete horse dossiers, generate predictions, call ChatGPT/Racing Expert automatically, or place wagers.** Those are separate subsequent integrations.
- The old `tools/build_full_card.py` is still hard-coded to 2026-10-01 and is not called.
- If a change to the HKJC website causes the verification to fail, do not use another meeting's returned card as a substitute; inspect the output notes and update the parser.

## Cost controls
- The job uses GitHub-hosted `ubuntu-latest`, with no Codespace needed.
- Each job has a five-minute limit. The schedule is about two runs/day, so the theoretical maximum is ~300 runner-minutes per 30-day month (not counting manual workflow runs or other workflows).
- The repository is public; GitHub normally provides free standard-runner Actions usage for public repositories. Billing settings are separate and should remain capped per account preferences.
- To disable automation, open the workflow in GitHub Actions and choose **Disable workflow**.

## How to request analysis in ChatGPT
With the GitHub plugin connected, ask: "Read reports/hkjc/latest.json in my sampocker/HKJC-Horse-Racing-ML-Research-Project repository. Verify the status and meeting date, then analyze the card using Racing Expert methodology. Identify missing data rather than inventing it."
