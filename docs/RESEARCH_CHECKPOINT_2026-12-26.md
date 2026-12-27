# HKJC continuation checkpoint — December 26, 2026 (New York)

Repository inspected at `8cb3025686c05611a3919b711eff319fd9081764`.
This checkpoint records verified implementation work, not a model-performance result.

## What was verified

- Read the supplied Benter (1994) and Bolton–Chapman (1986) PDFs and inspected
  the research modules and workflows through the connected GitHub application.
- Benter's equation (1) uses a logit on log fundamental/public probabilities;
  equation (4) is combined pseudo-R² minus public pseudo-R². The existing
  implementation follows these definitions. Second-stage fitting must use
  out-of-sample fundamental predictions. No fitted second-stage coefficients
  are established by the research utilities.
- Bolton–Chapman partial rank explosion removes earlier finishers from each
  successive choice set. Their equation (13) caps usable choices at field size
  minus one. The existing implementation follows that structure.
- The successful dedicated math workflow was run `52036791399`. The later
  repository-wide CI run `52037090085` failed at Ruff lint (25 reported errors),
  before formatting, typing or full tests ran. These statuses must not be
  described as a passing repository-wide suite.
- The collection workflow is enabled. Its two existing daily cron times were
  left unchanged; no ChatGPT task or new recurring job was created.
  GitHub run `52018869685` completed successfully at the stored report's
  collection cycle. This was checked from Actions run metadata.

## Existing data, with its observation time

The committed report was checked at **2026-12-27 06:34 Hong Kong time**
(December 26 in New York). It is a stored observation, not a fresh live check:

| Item | Stored state |
| --- | --- |
| December 29, 2026, Happy Valley | 9 nomination groups, 108 nominees |
| January 1, 2027, Sha Tin | 11 nomination groups, 142 nominees |
| Nearest-meeting profiles | 103 of 108 present, 5 fetch failures |
| Research packet | Happy Valley nominations only, 108 rows / 108 unique horses |
| Verified declared card | None accepted |

`latest.json` rejected possible GraphQL fallback cards: only 3/147 names
matched Happy Valley entries and 4/147 matched Sha Tin entries. This is evidence
that those particular wrong cards were rejected, not proof that every future
fallback will be detected. The current name-overlap threshold is a heuristic;
it does not prove exact per-race horse/saddle alignment.

### Fresh independent declaration verification

A fresh run of the existing collector completed successfully at **2026-12-27
09:29:59 HKT** and accepted the December 29 Happy Valley declaration feed:
9 races, 108 declared runners and 18 additional standby rows. January 1 Sha Tin
was still rejected (0/120 entries matched); January 6 entries were unavailable.

At **2026-12-27 01:32 UTC**, all nine official HTML race cards were independently
retrieved. All 108 active runners matched the GraphQL card exactly on saddle
number, horse ID, draw, handicap weight, jockey code and trainer code. Each
race had 12 active runners. Official HTML supplied post times, race names,
distance, turf/course and class, which the GraphQL card query does not contain.
Standbys were excluded from active fields. Declarations remain provisional.

The new `reports/hkjc/observations/` records preserve the collector observation,
the exact field comparison with source URLs, retrieval times and source-body
checksums, and the odds probe described below. Previous `latest*` records were
left unchanged; the new records are separate dated observations.

Horse biographies are not complete historical race fields. They may contain
current trainer, age, ratings and cumulative earnings that were unavailable
before historical races. Filtering start dates alone does not make every
biography field safe for historical training.

## Video evaluator improvements

`tools/evaluate_video_ablation.py` now:

- Rejects malformed runner IDs, invalid dates, date/post mismatches, missing
  forecasts, mismatched fields, invalid probabilities and non-pre-race times.
- Checks optional `training_cutoff_utc` and `features_available_at_utc` against
  the forecast time when supplied. These are consistency checks, not proof of
  provenance or a substitute for a leakage audit.
- Gives equal fractional credit to tied favorites; score no longer depends on
  runner-list order.
- Resamples entire Hong Kong meeting dates for paired log-loss intervals,
  preserving within-meeting dependence and race-weighted means. An interval is
  unavailable with one meeting date, regardless of its number of races.
- Reports calibration bins, reproducible bootstrap settings and per-race scores
  alongside aggregate log loss, multiclass Brier and accuracy.

Few meeting dates still yield unreliable intervals. The three comparisons are
exploratory, without a multiple-testing adjustment. Freeze the primary contrast
and test period before confirmatory analysis. Calibration bins are descriptive
and have no independent-runner confidence intervals.

The scorer validates supplied forecasts; it cannot establish model training,
feature availability, identical forecast horizons, actual off-time accuracy,
odds provenance or genuine held-out status from timestamps alone. It accepts
a single winner; dead heats require a separately specified scoring convention.

## Offline odds snapshot foundation

Inspection found that `parse_odds` attaches the **requested** race number to
returned pools and drops raw pool identity/leg information. `parse_card` likewise
labels a returned meeting with the requested date/venue. Do not use these labels
alone to certify the meeting identity.

New `src/hkjc/research/odds_snapshot.py` provides a separate fail-closed validator
and append-only archive helper, without altering the current race-day path.

Required inputs are original UTF-8 response bytes, an independently verified
declared field, and explicit request, collection and post times. Checks include:

- Local meeting date/venue/race, raw pool ID and pool-leg identity.
- Exactly one WIN and one PLA pool, both in verified open states.
- Distinct saddle/horse mappings, complete active fields and consistent scratches.
- Source timestamps preserved separately from collection timestamps, with a
  configurable maximum source age (default 300 seconds).
- Rejection of nominations, simulcast pools, closed/settled pools, future/stale
  timestamps, missing odds and unknown/duplicate saddle numbers.

Archives retain the exact source text and SHA-256 checksum in newly named files
opened exclusively. Tests prove older observations are not overwritten. No raw
odds from this turn were committed as if they were live observations.

The strict legacy pool ID pattern (`YYYYMMDD` + `ST/HV` + `WIN/PLA` + race number)
and `START_SELL` states are intentionally conservative and are not established
as a general current local-feed contract.

The fresh December 29 Happy Valley R1 probe returned IDs
`MTG_20261229_0001PLA1` and `MTG_20261229_0001WIN1`, both in `INITIAL` state,
with null update timestamps. It was rejected and archived as unusable odds.
This reveals a local ID format that the legacy fixture did not establish.
Do not infer venue from the `0001` segment. Before accepting this format,
establish independent meeting/venue/field identity and pool-state semantics;
then extend the validator and tests. A real **open** local pool has not been
validated. The observed initial response supplies no usable timestamped quote.
The archived S5 fixture is simulcast data and is explicitly rejected for local
use. The declaration's claimed provenance must be audited by the caller.
Displayed odds remain tagged **unverified convention**, with no market
probabilities generated. Confirm gross/net meaning from matched official
examples before converting. PLA quotes must never be normalized into WIN
probabilities.

## Validation

90 offline tests passed locally across:

```
tests/test_bolton_research.py
tests/test_benter_research.py
tests/test_video_ablation.py
tests/test_odds_snapshot.py
```

The two new test modules use clearly synthetic examples. One test additionally
uses the existing S5 capture to confirm rejection of nonlocal odds. The four
new/changed Python implementation/test files pass Ruff lint and formatting.
The existing lightweight math workflow now includes both new suites and runs
when their files change. This does not fix unrelated full-repository CI issues.

## Video access reconnaissance

Official discovery pages:

- [HKJC multimedia showcase](https://www.hkjc.com/english/press/showcase.asp)
- [Official replay/player example, October 26, 2025, race 2](https://racing.hkjc.com/contentAsset/videoplayer_v4/video-player-iframe_v4.html?date=20251026&lang=eng&no=02&type=replay-full)
- [HKJC copyright notice](https://www.hkjc.com/english/copyright.htm)

Searchable official pages expose race replay and patrol replay controls. Opening
the dated player through text retrieval returned no readable player content;
playback, file access and historical coverage were not verified. Public player
visibility does not establish permission for bulk download or ML processing.
The copyright notice reserves reuse rights; no research download authorization
has been established. No video was downloaded or processed in this turn.

## Next execution order

1. Verify exact final declarations, race metadata and source timestamps for the
   next meeting. Compare every accepted saddle/horse ID against an independent
   official source; a name-overlap threshold alone is insufficient.
2. Capture one local WIN/PLA response and validate pool identity, field joins,
   scratches, displayed-odds convention and source times against the page.
   Archive rejected raw responses separately with reasons; do not score them.
3. Build historical full-field manifests keyed by date/venue/race and horse ID.
   Include event time, availability time, retrieval time, source, scratches,
   finish order/dead heats, distance/surface/going and feature provenance.
4. Freeze chronological train/calibration/test windows by whole meeting date.
   Train preprocessing on train only. Treat race-constant covariates such as
   distance/going through horse interactions or separate models: a shared
   additive coefficient cancels from a conditional race softmax.
5. Fit E=1/2/3 baseline variants, create honest calibration forecasts, fit the
   Benter combination on calibration only, then evaluate frozen test races.
6. Establish permitted and reliable replay access. Run a small usability pilot
   before investing in tracking: horse identification, occlusion, camera cuts,
   missingness and repeatability first. Candidate labels are blocked momentum,
   wide running and late acceleration; do not pretend camera-space pixels are
   calibrated ground distance or physical acceleration.
7. Only prior-race video available before each target forecast may enter its
   features. Annotators should be blinded to future target-race results.
   Compare against both traditional features and already-published running
   comments/sectionals to test whether video contributes new information.
8. Score matched A/B/market forecasts on the same unseen fields and horizon;
   separately compare fitted A+market and B+market variants. Preserve model
   versions, input manifests, forecasts, outcomes, failures and evaluations.

No validated improvement over the public market has yet been demonstrated.
