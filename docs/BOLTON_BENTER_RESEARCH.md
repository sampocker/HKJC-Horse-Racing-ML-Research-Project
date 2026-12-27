# Research protocol: Bolton–Chapman (1986) and Benter (1994)

This is a scientific research framework for the HKJC project. The 1986 Bolton–Chapman paper studied a restricted sample of **200 US races**, not a ready-made modern HKJC system. Benter's 1994 report extends this method using Hong Kong racing. Historical coefficients/results are background evidence, not current validated performance.

## Three separate models to compare

1. **Fundamental multinomial logit**: predict each runner's win chance based solely on pre-race horse/jockey/race attributes, using full race choice sets. Implementation: `src/hkjc/research/bolton.py`. All win probabilities sum to one per race.
2. **Public market forecast**: convert timestamped final/near-final WIN odds to normalized implied probabilities using correct HKJC **gross vs net odds** convention and scratches. Implementation: `src/hkjc/research/benter.py`. Do not treat preliminary live odds as final odds.
3. **Combined Benter model**: proportional to fundamental_probability**alpha * public_probability**beta, with alpha/beta *fitted* on earlier races using OUT-OF-SAMPLE fundamental forecasts, not fitted on races also used to train the fundamental model.

We must report log loss, Brier score, top-choice win rate, probability calibration by decile, McFadden-style pseudo-R2, and Benter's incremental pseudo-R2 (combined minus public). An improved raw top-pick rate without improved out-of-sample log likelihood is insufficient.

## Bolton–Chapman feature inventory (paper pp. 1046–48)

- LIFE%WIN: horse's last two years of starts and wins.
- AVESPRAT: track-adjusted speed rating average of last four starts.
- W/RACE: recent earnings per start.
- LSPEDRAT: last prior race's track-adjusted speed rating.
- JOCK%WIN, JOCK#WIN and JMISDATA: jockey wins and missingness based only on information *available before that meeting*.
- WEIGHT: officially declared carried weight, rather than historical/nomination weight.
- POSTPOS: officially declared draw.
- NEWDIST: paper's indicator for moving to a new longer distance. Its original one-mile threshold came from a sample restricted to races of 1–1.25 miles; **not directly applicable** to Hong Kong 1000m–2400m races. Define alternative distance-change features and select by validation.
- HKJC extensions: venue, turf/AWT, going, course configuration, recent sectional times, days since last run, trainer, race class and interactions (the paper could hold track/surface conditions fixed but our data do not).

**Do not invent** AVESPRAT, W/RACE, sectional figures, jockey percentages or official declared details if missing. A profile with only historical finishing positions is not a fully populated Bolton–Chapman feature vector.

## Rank-ordered outcomes (Bolton–Chapman pp. 1044–46)

Train three variants of the fundamental model using the same pre-race feature rows: winner only (explosion depth E=1), first and second (E=2), first/second/third (E=3). Rank explosion forms sequential choice sets, excluding earlier finishers before each subsequent choice. Race winner log loss is evaluated on *untouched later race dates* across all three variants.

Do **not** train on every finishing position: race placings near the back may be noisier, and rank models can be misspecified. Compare E=1/2/3 on strict holdouts, and account for clustering by race rather than treating exploded rows as new independent calendar events.

## Training and evaluation

1. Accumulate verified entire HKJC race fields with correct declared runners, official result order, track, surface, distance, date and horse history strictly before start.
2. Build standardized features with missingness flags. Compute standardization parameters on historical TRAIN races only.
3. Walk-forward training/validation/test by race date; never randomly mix entries from the same or future meetings into training. Preserve timestamped predictions, model version, feature values, declared field and actual later results.
4. Fit rank-ordered multinomial logits on training races; compare E=1/2/3 on subsequent untouched races.
5. Generate fundamental out-of-sample predictions, then fit Benter alpha/beta on a separate later **calibration** interval (not the final test interval); compare to public-only baseline on test interval.
6. Fit corrected Harville place/order exponents gamma/delta **using training data only**, compare against standard Harville and direct empirically fitted finish-order models. Benter's historic .81/.65 values are research references only.
7. Report the sample size, missing coverage, date window, train/calibration/test boundaries, race-specific calibration, breakdown by course, surface, distance and going, and uncertainty intervals.
8. Record hypothetical returns as **paper-only scoring**, using observed final dividends and a clearly fixed selection policy declared *before* results. Separate odds-snapshot comparisons from settlement-dividend calculations. Do not optimize policy thresholds on test outcomes.

## Existing status (as of Dec 26, 2026)

- Automatic official nominations + historical profile collection and research packet: operational.
- Final declared card: contingent on official publication and verification.
- Live odds: live API client and fixture tests exist, but **race-day field/odds joining not yet proven live**.
- Historical 500–1000+ **complete racing fields**: not yet assembled and audited to the standard Benter describes; scraped horse biographies alone do not supply a complete training sample.
- Mathematical foundations now added: `src/hkjc/research/bolton.py` and `src/hkjc/research/benter.py`, with offline unit tests. They are not fitted predictors, and no verified forecast accuracy should be claimed yet.

## Reference readings

The supplied Steven L. Brecher (1980) book has now been checked against its
original printed text, excluding handwritten annotations. See
[the Brecher source audit and integration notes](BRECHER_1980_RESEARCH.md)
for scan order, feature definitions and tested primitives. Its time-regression
model is distinct from the multinomial-logit baseline; no historical US
coefficients are transferred into the HKJC predictor.

- Ruth N. Bolton and Randall G. Chapman (1986), *Searching for Positive Returns at the Track: A Multinomial Logit Model for Handicapping Horse Races*, Management Science 32(8), pp. 1040–1060. Uploaded by the researcher.
- William Benter (1994), *Computer Based Horse Race Handicapping and Wagering Systems: A Report*, in *Efficiency of Racetrack Betting Markets*, pp. 183–198. Uploaded by the researcher.

## Next live HKJC experiment

Continuation audit, evaluator validation and offline odds snapshot checks are
recorded in [the December 26 checkpoint](RESEARCH_CHECKPOINT_2026-12-26.md).
The new snapshot validator is not yet wired into live collection; its pool
identity convention and horse mapping require a local live-meeting test.

On the next declared meeting day: validate WIN and PLACE live feed and correct horse number for each race; timestamp snapshots, keep original payloads, record scratches and race state; ensure no odds joins or race cards from the wrong meeting. Do not fit alpha/beta or claim improved predictions before genuinely out-of-sample data exists.

