# Feature: Features

**From build-plan:** feature 9
**Build attempt:** 1
**Branch:** feature/features
**Status:** verified

## Goal

Build the model inputs for every district, season and year. Each input is dated
before that season's issue date, so it is leak-free. One pipeline command writes
a long feature table to `data/features/`. A function produces the same table
with every climatology-based value (SPI/SPEI fits, soil-moisture anomaly) fitted
only on a given set of reference years. Feature 11 will call it once per
training fold so that test years never shape the inputs.

The target stays the season label from feature 7 (`drought_moderate_or_worse`,
seasonal SPI <= -1). Per LABEL_CHECKS.md option 1, the forecast is described as
the chance of a **seasonal rainfall shortfall**, not of crop loss or reported
drought (see Open questions).

## In scope

- **Issue dates:** Season A of year Y is issued on Y-08-31 (rains Sep-Dec).
  Season B of year Y is issued on the last day of February of Y (rains Mar-May).
- **Availability rule:** a monthly value is known on the last day of its month
  plus a per-source publication lag (constants in `features.py`):
  - district climate table (CHIRPS v3 rain, ERA5-Land): 30 days
  - ONI (`nino34_oni`): 15 days (Nov 2026 was already on file on 2026-12-10)
  - DMI (`iod_dmi`): 193 days (the file fetched on 2026-12-10 ended at May 2026)

  Each feature uses the latest month whose `known_at <= issue_date`. The month
  is computed from the rule, not hardcoded. With these lags the latest climate
  month is July (Season A) or December of the year before (Season B: January is
  known on 2 March, after the issue date). Corrected during implementation; the
  spec first said January.
- **Features**, ten per district, season and year:

  | `feature_name` | Value |
  |---|---|
  | `oni_latest` | ONI at the latest known month |
  | `oni_change_3m` | that value minus the ONI 3 months earlier |
  | `dmi_latest` | DMI at the latest known month |
  | `dmi_change_3m` | that value minus the DMI 3 months earlier |
  | `spi_1` | district SPI-1 at the latest known climate month |
  | `spi_3` | district SPI-3 at the latest known climate month |
  | `spei_3` | district SPEI-3 at the latest known climate month |
  | `soil_l2_anomaly` | `soil_m3_l2` at that month as a z-score against the same calendar month in the reference years, per district |
  | `prev_season_spi` | seasonal SPI of the latest season that ended before the issue date (Season A of Y uses Season B of Y; Season B of Y uses Season A of Y-1) |
  | `prev_season_spei` | the same with SPEI |

  The ONI and DMI values are the same for every district in a season-year.
- **Reference-year fitting:** `spi()` and `spei()` in `drought_labels.py` gain
  an optional boolean `reference` mask. The fit uses only the valid reference
  values and is then applied to all values. `standardized_table()` gains
  `reference_years: set[int] | None`. `None`, the default, means all years, so
  the existing label outputs stay byte-identical. `MIN_VALUES` counts reference
  values only.
- `build_features(climate, indices, reference_years)` returns the long table.
  `python -m dropre_pipeline.features` fits on all years and writes
  `data/features/features_season.csv`.
- Rows are produced for a (district, season, year) only when the climate table
  holds that district's latest known month. A missing index or standardized
  value (for example SPI-3 in 1981) is written as an empty value, not dropped.
- A guard raises `ValueError` if any row has `known_at > issue_date`.
- README section for the command, the availability rule and the reference-year
  rule.

## Out of scope

- Historical drought rate, persistence and logistic baselines (feature 10).
  `prev_season_spi` is an input here; the persistence baseline is built there.
- Year-blocked splits and choosing the training years for each fold (feature 11).
- Model training, calibration and tiers (features 12-14).
- Seasonal forecasts, NDVI and satellite soil moisture as inputs (feature 22).
- Operational fetching of the latest data at issue time (feature 17).
- Changing the label definition, the drought thresholds or the DMI source.
- Deleting the stale, gitignored `data/features/climate_indices.parquet`.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit.

## Build steps

- [x] **1. Fit SPI/SPEI on reference years.** Add the `reference` mask to
  `spi()` and `spei()`, and `reference_years` to `standardized_table()`. Defaults
  keep current behaviour.
  Done when: new tests show (a) with a mask, values in non-reference years do
  not change the fit, so other years' results are unchanged when a non-reference
  year is perturbed; (b) the default equals passing every year. `python -m pytest`
  passes. Rerunning `python -m dropre_pipeline.drought_labels` leaves
  `git diff --stat data/processed` empty.
- [x] **2. Feature builder.** Create `pipeline/dropre_pipeline/features.py` with
  issue dates, lag constants, latest-known-month selection, the ten features and
  `build_features()`. It reuses `standardized_table`, `season_labels` and
  `SEASONS` from `drought_labels.py`.
  Done when: tests in `pipeline/tests/test_features.py` pass for:
  - issue dates, including the 29 February of a leap year
  - latest month chosen per source at a lag boundary
  - every `known_at <= issue_date`, and the guard raising when this is violated
  - leak check: perturbing any climate or index value dated after a row's
    `known_at` month leaves that row unchanged
  - reference check: perturbing a non-reference year changes no row whose
    inputs are in other years
  - `prev_season_spi` pairing for both seasons
  - no rows for a missing latest climate month
  - an empty value for a missing index month
- [x] **3. Command, output and docs.** Add `main()`. It reads
  `climate_district_monthly.csv` and `climate_indices.csv` from `paths.py`,
  builds with all years as reference, and writes the CSV atomically (reuse
  `_write_csv` from `drought_labels.py`). It prints rows per season, the year
  range and the non-empty count per feature. On `OSError`/`ValueError`/`KeyError`
  it exits 1 with a one-line message. Add the README section.
  Done when: `python -m dropre_pipeline.features` writes
  `data/features/features_season.csv` with 10 features per key and no
  `known_at > issue_date`, and the printed summary is pasted in the review
  handoff. `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/drought_labels.py`: reference-year option
- `pipeline/dropre_pipeline/features.py`: new
- `pipeline/tests/test_drought_labels.py`: reference-year tests
- `pipeline/tests/test_features.py`: new
- `pipeline/README.md`: Features section; replace the leakage warning with the
  reference-year rule
- Output: `data/features/features_season.csv` (gitignored, re-creatable)

## Data / contracts

`features_season.csv` follows the FeatureRow model, using the repo's existing
`district` key (the district name) rather than `district_id`:

| Column | Type | Notes |
|---|---|---|
| `district` | str | as in `climate_district_monthly.csv` |
| `season` | `A` \| `B` | |
| `year` | int | calendar year of the rains, as in the labels |
| `issue_date` | `YYYY-MM-DD` | Y-08-31 or the last day of Feb Y |
| `feature_name` | str | one of the ten names above |
| `value` | float, 4 decimals, empty when missing | |
| `known_at` | `YYYY-MM-DD` | last day of the latest input month plus its lag; always `<= issue_date` |

The table is sorted by district, season, year and feature_name. Each run
rewrites it. Its fits use all years, so it serves inspection and final training
only. Evaluation must call `build_features(..., reference_years=train_years)`.

## Testing

pytest (`cd pipeline && python -m pytest`) on small synthetic tables in the style
of `test_drought_labels.py`. The leak and reference checks are the main proof of
"leak-free". At spec time the baseline is 67 passed. The real-data run in step 3
is the only end-to-end evidence. No model skill is claimed in this feature.

## Notes for the AI

- The lags are reversible constants. Keep them in one dict with a comment giving
  the evidence for each value. Do not invent more precise publication dates.
- ONI `month` is already the last month of its 3-month window (feature 6), so no
  shift is needed.
- `prev_season_*` must come from the reference-fitted standardized table, not
  from `drought_labels_season.csv`, whose fits use all years.
- The 4-decimal rounding in the source CSVs is fine as input.
- Do not touch `label_checks.py`, the labels' thresholds or season windows.

## Open questions

1. **Target (LABEL_CHECKS.md "Decision needed before feature 9").** This spec
   assumes **option 1**: keep the SPI season labels and describe the forecast as
   a seasonal rainfall shortfall. Approving this spec records that choice. The
   inputs here barely depend on it. Only `prev_season_*` would change if the
   label changed.
2. **DMI is not timely.** The current NOAA PSL file (`dmi.had.long.data`) lags
   about 6 months. Under the 193-day lag, Season A sees only January's DMI, and
   Season B sees the previous July's. The IOD is the main predictor of the
   Sep-Dec rains, so this feature would add little. This does not block
   feature 9, because the lag rule keeps it honest. Recommendation: before
   feature 12, run `/fix` to switch to a timely DMI series (for example NOAA's
   OISST-based weekly DMI) and update its lag constant.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9653,"specSha256":"a4b07683be6ac239f1af5dcdd4653880f94d306902e7619266e554be92428a59","branch":"refs/heads/feature/features","head":"9ece9ba80c42cf9ea0a2ce402ea070c728fa7380","baseRef":"refs/heads/main","baseCommit":"9ece9ba80c42cf9ea0a2ce402ea070c728fa7380","sourceTree":"2eb74991ac04f3630a46354d80c58d84fe66048b","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```
cd pipeline
python -m dropre_pipeline.features
```

Expected:

```
Wrote 27000 rows to ...\data\features\features_season.csv
  Season A: 1350 district-years, 1981 to 2025
  Season B: 1350 district-years, 1982 to 2026
```

followed by ten feature lines, each `2700 of 2700 filled`.

This proves: the leak-free feature table is built from the real processed data, ten features per district-season.
