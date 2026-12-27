# Brecher (1980): original printed text and HKJC research integration

Source: Steven L. Brecher, *Beating the Races with a Computer* (1980), supplied
as `631867972-Beating-the-Races-with-a-Computer-0.pdf`.

Source SHA-256:
`54bb78865f373129594905929cdff43be959cbed0b0c610fb13fcaf49c552b2f`.

## Source handling and completeness

The user's instruction is to use **only the original printed text**. Handwritten
annotations, handwritten equations, circles, arrows and apparent corrections
are excluded from the research. Mathematical definitions implemented below were
checked visually against the typeset originals, not inferred from annotations
or accepted from unreviewed OCR. The original uploaded PDF remains unchanged.

The PDF has 53 scanned sheets, mostly two book pages per sheet. It contains the
preface, copyright/contents, all eleven chapters, appendices A/B/C and author
biography. The numbered main-text sequence and appendix sequence appear
complete. This is a content/continuity check, not comparison with a second
physical copy or a guarantee of every original front-matter leaf.

**Appendix B is scanned out of order.** PDF sheets 44-46 show B-10 through
B-15 before sheets 47-50 show B-2 through B-9. B-16 is on sheet 51 beside C-1.
Use the printed page labels rather than treating PDF sheet order as book order.

| Material | Printed pages | One-based PDF sheets |
| --- | --- | --- |
| Chapters 1-3 | 1-1 through 3-4 | 4-10 |
| Regression explanation | 4-1 through 4-10 | 10-15 |
| Database | 5-1 through 5-3 | 15-16 |
| Weighting and normalization | 6-1 through 6-9 | 17-21 |
| Model construction | 7-1 through 7-6 | 22-25 |
| Kelly discussion | 8-1 through 8-10 | 25-30 |
| Simulation and limitations | 9-1 through 9-10 | 30-35 |
| Implementation and conclusion | 10-1 through 11-1 | 35-39 |
| Bibliography | A-1 through A-6 | 40-43 |
| Appendix B introduction | B-1 | 43, right |
| Feature definitions and early tables | B-2 through B-9 | 47-50 |
| Later tables | B-10 through B-15 | 44-46 |
| Final table | B-16 | 51, left |
| Database specification | C-1 through C-3 | 51-52 |

## What Brecher actually modeled

Brecher's main predictor was **multiple linear regression of adjusted finishing
time**, followed by an empirical pairwise comparison and race-probability
construction (printed 3-4, 7-3, 9-1 through 9-3). It is not the race-level
multinomial-logit estimator used by Bolton-Chapman, nor Benter's fitted
fundamental-plus-public logit. Keep these methods distinct.

The study used 1,345 selected NYRA races from April 2 through December 29, 1973.
Appendix C excludes maidens, two-year-old races, added-money events and jumps.
The printed test procedure set aside every third race in chronological order,
leaving 896 development races and 449 test races (7-2, 9-1, 9-4, C-1).
This avoids reusing the same race outcome for coefficient fitting, but is
**not** a strictly forward chronological test: later development races can
occur after earlier test races. Our HKJC evaluation must retain its stricter
whole-meeting train/calibration/future-test windows.

## Printed methods worth testing

### 1. Recency weighting (6-1 and 6-2)

The printed exponential weighting is:

`w(age) = exp(-min(age_in_days, 180) / 75)`.

The author says the shape was selected by judgment. Treat 75 and 180 as
historical settings, not modern HKJC estimates. The age cap creates a floor
for very old observations; it does not delete observations older than 180 days.
Compare this weighting with unweighted form and alternative decay settings
selected entirely within the earlier training/validation data.

Implementation: `recency_weight` and `weighted_history_mean` in
`src/hkjc/research/brecher.py`. The parameters are explicit required arguments,
so no historical setting is silently installed in the current predictor.

Our timestamped-history wrapper is a modern engineering extension: each value
has an event time and an availability time. A value can enter a feature only
after its event and once it was available by the forecast cutoff. No eligible
history returns missing data (`None`), not a fabricated zero. Supply one horse
and one feature per call, with duplicates resolved upstream.

### 2. Position relative to field size (6-4)

The printed transform is:

`normalized_position = 0.5 - (ordinal_position - 0.5) / actual_starters`.

Higher is better. A position among twelve starters differs from the same
position among three. Use actual starters in that historical race, excluding
scratches, rather than the target race's field size or nomination count.
The printed five-runner example and whole-field zero-sum/symmetry are tested.
Nonfinishers and dead heats need a separately declared policy; this primitive
does not invent ordinal finishes for them.

### 3. Adjusted time relative to a baseline (6-6 through 6-9)

The printed standardized normalized time is:

`SNT = (elapsed_time + track_normalization_factor) / base_time - 1`.

Lower/more negative values mean faster adjusted performances. This is a
ratio against a modeled baseline, not statistical z-score standardization.

The surrounding procedure estimates race par times by distance and conditions,
uses the leading finishers to represent a race's average time, and derives a
track variant from **other** races on the same course/day/official condition.
At least two such other races were required. The printed discussion explicitly
recognizes that sample-race features must not depend on future race information.

Only the final arithmetic primitive is implemented. There is no fabricated
HKJC base-time model or track variant. If a historical time figure uses the
rest of its meeting, its availability must reflect completion/publication of
all those inputs; it can become a later-meeting feature but cannot be treated
as known beforehand during the same meeting. Surface, rail, going, distance
and class need modern HKJC specifications and earlier-data fitting.

### 4. Changes from a horse's own prior conditions (7-3/7-4, B-2/B-3)

Useful candidate features include current carried weight minus recency-weighted
prior carried weight, current distance minus recency-weighted prior distance,
historical early position and late progress, and prior success at a similar
distance/surface. These are candidates, not established improvements.

Brecher's distance-success thresholds and US miles/furlongs are historical
definitions. Do not silently replace a mile with a rounded metric distance or
transfer the old thresholds/coefficients into Hong Kong. Missing fields must
remain explicit. The book's cold-start substitution for horses lacking form
(7-4) is not adopted by our new primitives.

## How to read the reported simulation results

The original printed text distinguishes all-sample tables from test-only tables
(9-4), acknowledges that final odds were assumed known in the simulation (9-5),
and adjusts reported returns to a 14% takeout convention (9-6/9-7).
It also discusses pool impact, differences between simulations and execution,
and the uncertainty of small samples or changing conditions (9-7 through 9-10).

Consequently, those historical results are not measured modern HKJC returns,
and a replay using final odds is not equivalent to a feasible pre-post forecast.
The original US net-odds convention is not evidence about the current HKJC
display/API convention. Preserve that unresolved convention audit separately.

The chapter 9 probability conversion was an empirical approximation built for
the available computer resources. Its historical pairwise mapping, coefficients
and reported profits are not installed as current prediction parameters.

## Controlled integration with Bolton-Chapman and Benter

1. Keep the present race-level logit baseline as the reference model.
2. Assemble and audit complete historical fields and as-of feature availability.
3. Add the three chapter 6 feature families separately, keeping identical fields,
   outcomes, training windows and market snapshots across comparisons.
4. Fit all normalizers, decay settings and model coefficients on earlier data.
   Preserve a missing-history flag and evaluate coverage as well as loss.
5. Select additions within validation windows. Evaluate the frozen final model
   on future meetings; fit its Benter market combination using honest separate
   calibration forecasts.
6. Add video features only after this traditional feature baseline is established.
   In particular, published running positions/comments and time adjustments are
   important comparators for claimed extra video information.

## Implementation status

`src/hkjc/research/brecher.py` contains auditable feature primitives and an
availability-aware history mean. `tests/test_brecher_research.py` checks the
printed recency examples, position behavior, time signs/units, missingness,
invalid data and exclusion of future/unavailable observations.

All 33 new Brecher tests and the complete 123-test lightweight research suite
passed locally. The two new Python files pass Ruff lint and formatting checks.
The existing research workflow includes the new suite without a new schedule.

These functions do not train a modern HKJC model or automatically alter the
live pipeline. No predictive improvement or probability calibration is claimed.
The source PDF and complete OCR are not copied into the public repository;
this note is a paraphrased research audit with printed page references.
