# Feature: Satellite soil moisture

**From build-plan:** feature 22a
**Build attempt:** 1
**Branch:** feature/satellite-soil-moisture
**Status:** verified

## Goal

Test whether satellite soil moisture (ESA CCI SM, combined product, via the
Copernicus CDS) improves the Random Forest's drought forecasts. Download it,
average it to the 30 districts, turn it into a leak-free feature, and compare
the forest with and without it on the same out-of-sample rows. Keep it in the
forest for a season **only if the overall Brier score improves on both the
moderate and the severe target for that season** (decided with the user). The
comparison command is written so 22b (NDVI) and 22c (seasonal forecasts) reuse
it with their own features.

## In scope

- A CDS download and district averaging for ESA CCI SM monthly combined
  volumetric soil moisture, written to a tracked processed table.
- A `cci_sm_anomaly` feature (z-score per district and calendar month against
  the reference years only), dated by its own publication lag.
- A comparison command that cross-validates the forest with the current inputs
  and with the current inputs plus a named candidate, scores both, applies the
  keep rule per season and writes a tracked results file.
- Applying the result: if kept for a season, the forest (raw and calibrated),
  evaluation, forecast and data refresh use it for that season; if dropped
  everywhere, the result is recorded and the model is unchanged.
- README sections for the new data, feature, comparison and result.

## Out of scope

- NDVI (22b) and seasonal forecasts (22c).
- Showing satellite soil moisture on the dashboard, district pages or briefs
  (no backend or frontend change).
- Adding the candidate to the baselines (logistic) or XGBoost: the keep rule is
  about the production model, the Random Forest.
- Changing the existing ERA5-Land `soil_l2_anomaly` feature, the labels, the
  tiers, the calibration method or the tuning grid.
- Rewriting any issued forecast (none exist yet; the rule stands).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then review the feature as
a whole. Checkpoint commits are disabled. `/complete` creates the final feature
commit. After each step run `python -m pytest` from `pipeline/`; it must pass.

## Build steps

- [x] **1. Download and district table.** Before writing code, confirm on the
  CDS dataset page for `satellite-soil-moisture` the exact request fields
  (variable for volumetric surface soil moisture, `type_of_sensor` combined,
  `time_aggregation` month average, `type_of_record` CDR and ICDR, `version`,
  format) and the date the latest ICDR month was published; record both in the
  module docstring. Add `pipeline/dropre_pipeline/district_cci_sm.py` that
  requests the months it is given with `refresh.cds_client()`, saves the raw
  files under `data/raw/cci_sm/monthly/` (gitignored) with a tracked
  `manifest.csv` row per download (as the CHIRPS and ERA5-Land folders do), and
  averages each month to the 30 districts with the same cell weighting as
  `district_era5land.py` (reuse its grid and weight helpers). Write
  `data/processed/cci_soil_moisture_district_monthly.csv` with columns
  `district, year, month, sm_m3, valid_fraction` (4 decimals, atomic write):
  `valid_fraction` is the weighted share of district cells with data; `sm_m3`
  is empty when `valid_fraction < 0.5` (CCI has gaps under dense vegetation and
  in early years). Add the paths to `paths.py`.
  **Done when:** unit tests cover the averaging on a small synthetic grid, the
  gap rule and the empty-below-0.5 case; running the module writes all 30
  districts for every month from the product's first month to the latest
  published one, and the command prints the month range and the share of empty
  values per decade.

- [x] **2. Feature.** In `features.py`, generalise `soil_anomaly` to take the
  column so it serves both tables, add source `cci_sm` to `LAG_DAYS` with the
  evidence from step 1, and give `build_features` an optional `satellite_soil`
  table (default `None`). When given, each district-season-year gets
  `cci_sm_anomaly` from the latest month known by the issue date for that
  source (its own `known_at`, never after the issue date; `check_known` still
  guards it); when `None`, no `cci_sm_anomaly` rows are produced. Add
  `CANDIDATE_FEATURES = ["cci_sm_anomaly"]`, kept out of `FEATURE_NAMES`, and
  make `baselines.model_table` carry the candidate columns (NaN when absent) so
  the existing models still see exactly `FEATURE_NAMES`. The `features` command
  passes the table when the file exists.
  **Done when:** tests show the anomaly uses only reference years, rows respect
  `known_at <= issue_date` with the new lag, `None` produces no candidate rows,
  and every existing feature value is unchanged with or without the new table;
  all existing tests pass.

- [x] **3. Comparison command.** Let `predict_random_forest` take the feature
  list (default `RF_FEATURES`, so callers are unchanged). Add
  `pipeline/dropre_pipeline/extra_inputs.py`, run as
  `python -m dropre_pipeline.extra_inputs cci_sm_anomaly` (the argument must be
  one of `CANDIDATE_FEATURES`). It runs `evaluation.cross_validate` once with a
  predictor returning `historical_rate`, `random_forest` (current inputs) and
  `random_forest+<candidate>`, so all are scored on identical rows, then
  `evaluation.score`. Keep rule, per season: kept when the candidate's overall
  Brier score (unrounded, from the predictions) is strictly lower than the
  current forest's for both `moderate` and `severe`; a tie or any worse target
  drops it for that season. It writes `data/evaluation/extra_inputs.json`
  (tracked, no timestamps, floats to 4 decimals, deterministic), keyed by
  candidate so 22b/22c add their own entries: per season and target the two
  Brier scores and BSS, `n`, and per season `kept` (bool). Rerunning a
  candidate replaces only its entry. It prints the table and the decision.
  Errors (missing table, unknown candidate) exit 1 with a message, like the
  other commands.
  **Done when:** unit tests cover the keep rule (both better → kept; one worse,
  a tie, or both worse → dropped; seasons decided independently), the
  replace-only-this-entry write, and the predictor wiring on a small fixture
  table; the real run completes and its JSON is written.

- [x] **4. Apply the result to the model** (only if kept for at least one
  season; otherwise record "dropped" in the README and skip to step 6). In
  `random_forest.py` add `KEPT_EXTRA_FEATURES: dict[str, list[str]]` set from
  step 3's result and `rf_features(season)` = `RF_FEATURES` plus that season's
  kept extras; use it in `predict_random_forest`, `calibration.py` and
  `forecast.py`. `evaluation.py` and `forecast.py` read the CCI table and pass
  it to `build_features`. Rerun `python -m dropre_pipeline.evaluation` and
  commit the new `evaluation_results.json` (this can change `has_skill` and the
  track-record page's numbers; note any change in the README).
  **Done when:** tests show the forest uses the extra column only for the kept
  season(s) and a forecast for a kept season reads it; the evaluation rerun's
  forest scores match the comparison run's `random_forest+cci_sm_anomaly` scores
  for the kept season(s).

- [x] **5. Keep the data current** (only if step 4 ran). Extend
  `refresh.py` so the scheduled refresh also appends new CCI months after the
  last stored one (replacing the stored months that the ICDR can still revise,
  if step 1 found any), under the existing all-or-nothing write rule: nothing
  is written unless every source downloaded and every new month has all 30
  districts. Credentials stay `CDS_API_URL` / `CDS_API_KEY`.
  **Done when:** refresh tests with a fake CDS client cover the new table's
  append, its months and the all-or-nothing rule; existing refresh tests pass.

- [x] **6. Document.** README sections for the CCI table (source, licence and
  citation, request, gap rule, lag evidence), the `cci_sm_anomaly` feature, the
  comparison command, and the result table (both Brier scores and BSS per
  season and target, and the decision). Update the Features list and, if step 4
  ran, the model comparison table.
  **Done when:** the README states the decision with the numbers from
  `extra_inputs.json`, and `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/district_cci_sm.py` (new), `paths.py`
- `pipeline/dropre_pipeline/features.py`, `baselines.py` (`model_table`)
- `pipeline/dropre_pipeline/random_forest.py`, `extra_inputs.py` (new)
- If kept: `calibration.py`, `evaluation.py`, `forecast.py`, `refresh.py`
- `pipeline/tests/` (new `test_district_cci_sm.py`, `test_extra_inputs.py`;
  extend features, random forest and, if kept, forecast/refresh tests)
- `data/processed/cci_soil_moisture_district_monthly.csv`,
  `data/raw/cci_sm/monthly/manifest.csv`, `data/evaluation/extra_inputs.json`
  (tracked); raw `.nc` files gitignored
- `pipeline/README.md`

## Data / contracts

- **CCI district table** (`cci_soil_moisture_district_monthly.csv`):
  `district` (the `shapeName` used by every table), `year`, `month` (int),
  `sm_m3` (float m3/m3, empty when `valid_fraction < 0.5`), `valid_fraction`
  (0-1). One row per district and month; written atomically.
- **Feature row:** `cci_sm_anomaly` in the existing long `FeatureRow` format;
  `known_at` = month end + `LAG_DAYS["cci_sm"]`, always `<= issue_date`.
- **`extra_inputs.json`:** `{ "<candidate>": { "seasons": { "A": { "kept":
  bool, "targets": { "moderate": { "n", "brier_current", "brier_with",
  "bss_current", "bss_with" }, "severe": {...} } }, "B": {...} } } }`. BSS is
  against `historical_rate` on the same rows. Deterministic for the same data.
- No change to the forecast file columns, the API or the evaluation JSON
  schema. `model_version` stays the git commit.

## Testing

`python -m pytest` from `pipeline/` (225 tests pass on `main` before this
feature). New logic gets unit tests on small synthetic inputs; tests never call
CDS (fake client, as in `test_refresh.py`). The real download, the comparison
run (about two forest tunings, roughly 10-20 minutes) and, if kept, the
evaluation rerun are run by hand and their outputs committed. No frontend or
browser tests: nothing user-facing changes except evaluation numbers if kept.

## Notes for the AI

- Leakage is the main risk: the anomaly's climatology uses only
  `reference_years`, and the CCI lag must come from evidence (step 1), not a
  guess. If the ICDR lag means July is not known by 31 August, the feature uses
  an earlier month; that is correct, not a bug.
- Same rows: both forests come from one `cross_validate` call on one table, and
  `random_state` is fixed, so the only difference is the input.
- The decision is mechanical (step 3's rule). Do not tune the grid or change
  other inputs to make the candidate win.
- `has_skill` and the track-record page read `evaluation_results.json`; a
  changed file after step 4 changes what the app shows. Say so in the handoff.
- CDS request fields may differ from the names above; follow the dataset page
  and record what was used.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":11379,"specSha256":"45e77fbc9b605e3fbff65d0cb7ddbe60c0b6f142d7b92952a9b935fc7273a9e0","branch":"refs/heads/feature/satellite-soil-moisture","head":"4871ff15a3d334b42a3aafc1c7af44c7195abde3","baseRef":"refs/heads/main","baseCommit":"4871ff15a3d334b42a3aafc1c7af44c7195abde3","sourceTree":"d8aff88e7b7e9df631a115b741094913d670a786","landing":"local-merge","absentOptional":[]} -->

## Try it now

From the repository root, open `data/evaluation/extra_inputs.json`. Under
`cci_sm_anomaly` -> `seasons`, `A.kept` is `false` and `B.kept` is `true`,
with `targets.moderate.brier_with` `0.1355` against `brier_current` `0.1386`.

From `pipeline/`:

```sh
python -c "from dropre_pipeline.random_forest import rf_features; print(rf_features('B')[-1], len(rf_features('A')))"
```

Expected output: `cci_sm_anomaly 10`.
