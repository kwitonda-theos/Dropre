# Feature: Baselines

**From build-plan:** feature 10
**Build attempt:** 1
**Branch:** feature/baselines
**Status:** verified

## Goal

Build the three reference forecasts that every later model must beat: the
historical drought rate, persistence (the previous season's SPI) and a logistic
regression on a reduced feature set. Each one fits on training years only and
predicts held-out years. A command scores them leave-one-year-out, so the
project has honest out-of-sample baseline probabilities before any tree model
exists.

## In scope

- Two targets, each fitted and predicted separately:
  `drought_moderate_or_worse` (`moderate`) and `drought_severe_or_worse`
  (`severe`) from `data/processed/drought_labels_season.csv`.
- **Historical rate:** the share of training years with the target true, per
  district and season. It is the plain frequency, with no smoothing.
- **Persistence:** a logistic regression on `prev_season_spi` alone, per season,
  pooled over districts, fitted on training years.
- **Logistic:** a logistic regression per season, pooled over districts, on a
  reduced feature set that keeps one of each near-duplicate pair (the SPI side):
  `oni_latest`, `oni_change_3m`, `dmi_latest`, `dmi_change_3m`, `spi_1`,
  `spi_3`, `soil_l2_anomaly`, `prev_season_spi`. The SPEI features are left out.
- Persistence and logistic share one scikit-learn pipeline: median imputation,
  then standard scaling, then `LogisticRegression` with default settings (L2,
  `C=1.0`, lbfgs). Every row gets a probability, even with missing inputs.
- A leave-one-year-out (LOYO) runner. For each labelled year it rebuilds the
  features with `build_features(climate, indices, reference_years=train_years)`,
  fits all baselines on the other years and predicts the held-out year.
- Command `python -m dropre_pipeline.baselines`. It writes the out-of-sample
  probabilities to a CSV and prints the mean Brier score per season, target and
  baseline.
- README section.

## Out of scope

- Brier skill score, reliability diagrams, precision-recall, other split
  schemes, and results by decade (feature 11). The Brier score printed here is
  only a quick sanity check.
- Tuning `C` or feature selection beyond dropping the SPEI duplicates (any
  tuning belongs to the models, features 12-14).
- Pooled-over-districts historical rate.
- Calibration, tiers and the settings file (feature 14).
- Faster DMI source and other new inputs (feature 22 / a separate change).
- Refitting labels per fold. Labels stay as written by `drought_labels.py`
  (SPI fitted on all years); see Notes.
- Writing anything to `data/forecasts/` or the backend.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit.

## Build steps

- [x] **1. Inputs and historical rate.** Create
  `pipeline/dropre_pipeline/baselines.py` with:
  - `TARGETS` (`moderate` -> `drought_moderate_or_worse`, `severe` ->
    `drought_severe_or_worse`), `LOGISTIC_FEATURES` and `PERSISTENCE_FEATURES`
    constants.
  - A helper that pivots the long feature table to one row per
    `district, season, year`, with one column per feature, and inner-joins the
    labels on those keys. Rows whose target is empty are dropped for that target.
  - `historical_rate` fit/predict: the frequency per (district, season) over the
    training years.

  Done when: tests in `pipeline/tests/test_baselines.py` show:
  - the pivot and join keep every key and feature, with NaN preserved
  - the rate equals a hand-computed frequency
  - it ignores labels in non-training years (changing a test-year label leaves
    the prediction unchanged)
  - it is computed separately per district and season

  `python -m pytest` passes.
- [x] **2. Persistence and logistic.** Add one function that fits the
  impute -> scale -> logistic pipeline on the training rows for a given season,
  target and feature list, and predicts probabilities for the test rows.
  Persistence and logistic both call it, with their own feature lists.

  Done when: tests show:
  - probabilities are in [0, 1]
  - a row with NaN inputs still gets a probability
  - a synthetic table where low `prev_season_spi` drives drought gives
    persistence a higher probability for a drier input
  - changing test-year labels leaves predictions unchanged
  - Seasons A and B are fitted independently (changing Season B rows leaves
    Season A predictions unchanged)
  - the logistic baseline reads only `LOGISTIC_FEATURES` (an SPEI column change
    has no effect)

  `python -m pytest` passes.
- [x] **3. LOYO runner, command and docs.** Add the runner. For each labelled
  year it calls `build_features` with the other labelled years as reference,
  fits the three baselines for both targets on those years and predicts the
  held-out year. Then add `main()`:
  - It reads `CLIMATE_OUT`, `CLIMATE_INDICES_FILE` and `LABELS_OUT`.
  - It writes `data/features/baseline_predictions_loyo.csv` atomically with
    `_write_csv`.
  - It prints the mean Brier score per season, target and baseline, plus the
    elapsed time.
  - On `OSError`/`ValueError`/`KeyError` it exits 1 with a one-line message.

  Add the README "Baselines" section.

  Done when:
  - A runner test on a small synthetic dataset shows one prediction per
    labelled (district, season, year, target, baseline), and that each held-out
    year's features match `build_features` with that year excluded from the
    reference years.
  - `python -m dropre_pipeline.baselines` writes the CSV, with
    30 x 45 x 2 seasons x 2 targets x 3 baselines rows minus any rows with
    empty labels or no feature row. Observed: 16,020 rows. The 180 missing are
    Season B 1981, which has no feature row because the climate data starts in
    January 1981.
  - The printed Brier table and run time are pasted in the review handoff.
  - `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/baselines.py`: new
- `pipeline/tests/test_baselines.py`: new
- `pipeline/README.md`: Baselines section
- Reads `pipeline/dropre_pipeline/features.py` (`build_features`) and
  `drought_labels.py` (`CLIMATE_OUT`, `LABELS_OUT`, `_write_csv`); `paths.py`
  (`CLIMATE_INDICES_FILE`, `FEATURES_DIR`). No changes to these modules.
- Output: `data/features/baseline_predictions_loyo.csv` (gitignored by
  `data/features/*`, re-creatable)

## Data / contracts

`baseline_predictions_loyo.csv` is a long table with one row per district,
season, year, target and baseline. Floats are written to 4 decimals and each run
rewrites the file.

| Column | Type | Notes |
|---|---|---|
| `district` | str | district name, as in the other pipeline tables |
| `season` | `A` \| `B` | |
| `year` | int | year of the rains; the held-out year |
| `target` | `moderate` \| `severe` | |
| `baseline` | `historical_rate` \| `persistence` \| `logistic` | names match the overview's `EvaluationResult.baseline` enum |
| `probability` | float in [0, 1] | out-of-sample: fitted without this year |
| `observed` | int 0/1 | the label |

Sorted by `season, target, baseline, district, year`. No stored-format promise
beyond this file. Feature 11 may replace it.

## Testing

- `python -m pytest` from `pipeline/`. The baseline at spec time is 88 passed.
- New tests use small synthetic tables built like `pipeline/tests/test_features.py`,
  with no real data files.
- The real-data run in step 3 is evidence, not a test. Report its output as
  observed.

## Notes for the AI

- Use scikit-learn (`SimpleImputer`, `StandardScaler`, `LogisticRegression`,
  `make_pipeline`), already pinned in `pipeline/requirements.txt`. Add no new
  dependency.
- Leakage rules:
  - Everything fitted (rates, imputer medians, scaler, coefficients, SPI/soil
    reference fits through `build_features`) uses training years only.
  - Labels are the exception. `drought_labels_season.csv` fits SPI on all years,
    so a held-out year's label threshold includes that year. Record this in the
    README as a known limitation for feature 11 to revisit; do not change it here.
- With the severe target, a district can have no training-year events, so its
  historical rate is 0. Keep it: Brier handles 0. The tier rule's division by
  the rate is feature 14's concern.
- A single-class training set (possible only in tiny synthetic tests) must not
  crash silently. Guard it by raising `ValueError` with the season and target.
- Expect 45 `build_features` calls. If the real run takes over about 10 minutes,
  report it rather than optimising inside this feature.
- Do not commit `docs/progress-and-data.md` as part of this feature unless the
  user asks; it is currently untracked.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8942,"specSha256":"b93d3557c27aab8930b43ac2fc99ab053d66746f6281248d415f7a7171359920","branch":"refs/heads/feature/baselines","head":"8ad7344d925b84fc53ffea1ce3da0fe4d0354585","baseRef":"refs/heads/main","baseCommit":"8ad7344d925b84fc53ffea1ce3da0fe4d0354585","sourceTree":"28513551b13004f5f8309a471922123cb865ff58","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```
cd pipeline
python -m dropre_pipeline.baselines
```

Expected (after about two minutes):

```
Wrote 16020 rows to ...\data\features\baseline_predictions_loyo.csv
Leave-one-year-out mean Brier score (lower is better):
  Season A  moderate  historical_rate  0.1191  (n=1350)
  Season A  moderate  logistic         0.1362  (n=1350)
  Season A  moderate  persistence      0.1145  (n=1350)
  ...
```

followed by the Season A severe and Season B rows (Season B has n=1320) and the run time.

This proves: the three baselines are fitted leave-one-year-out on the real data for both targets, and the out-of-sample probabilities are written to a CSV.
