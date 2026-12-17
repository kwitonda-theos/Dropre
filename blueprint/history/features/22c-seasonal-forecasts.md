# Feature: Seasonal forecasts

**From build-plan:** feature 22c
**Build attempt:** 1
**Branch:** feature/seasonal-forecasts
**Status:** verified

## Goal

Test whether a dynamical seasonal rainfall forecast improves the Random Forest's
drought forecasts. Download ECMWF SEAS5 monthly precipitation forecasts from the
Copernicus CDS (decided with the user: same credentials as 22a; its hindcasts
cover 1981-2016 and real forecasts run from 2017, so the whole label history is
covered). Average them to the 30 districts, turn each season's forecast into a
leak-free `seas5_rain_anomaly` feature, and compare the forest with and without
it using 22a's command. Use the same keep rule: **kept for a season only if the
overall Brier score improves on both the moderate and the severe target for
that season.**

## In scope

- A CDS download of the SEAS5 forecast started in August (for Season A,
  September to December) and in February (for Season B, March to May) of every
  year from 1981. The download sums the season's months and averages them to
  the 30 districts, and the result is written to a tracked processed table.
- A `seas5_rain_anomaly` feature (a z-score per district and season against the
  reference years only), dated by the forecast's own release date.
- Making `extra_inputs.py` always load the tables of the inputs the current
  forest already uses. Season B's current forest uses `cci_sm_anomaly`, and
  without its table the comparison would test against the wrong model. (This
  change was written for 22b, which was dropped, so it is redone here.)
- Applying the result: if the forecast is kept for a season, the forest (raw and
  calibrated), evaluation, forecast and data refresh use it for that season. If
  it is dropped for both seasons, the result is recorded and the model is
  unchanged.
- README sections for the new data, feature and result.

## Out of scope

- NDVI (22b was dropped by the user).
- Other seasonal systems, the C3S multi-model mean, NMME, or forecast variables
  other than precipitation (temperature, for example).
- Showing the seasonal forecast on the dashboard, district pages or briefs (no
  backend or frontend change).
- Bias correction, downscaling, or using individual ensemble members or the
  ensemble spread as inputs.
- Adding the candidate to the baselines (logistic) or XGBoost.
- Changing the keep rule, the tuning grid, the labels, the tiers, the
  calibration method or `cci_sm_anomaly`'s status.
- Fixing the frontend pages that are frozen at build time (a separate `/fix`).

## Build loop

`workflow.stepReview` is `feature`: build all the steps, then review the feature
as a whole. Checkpoint commits are disabled. `/complete` creates the final
feature commit. After each step, run `python -m pytest` from `pipeline/`. It
must pass.

## Build steps

- [x] **1. Download and district table.** Before writing code, confirm on the
  CDS page for `seasonal-monthly-single-levels`, and record in the module
  docstring:
  - the request fields: `originating_centre` `ecmwf`, which `system` (5 or 51)
    covers which start dates in both the hindcast (1981-2016) and real-forecast
    (2017 on) periods, `variable` `total_precipitation`, the `product_type`
    (ensemble mean if offered, otherwise the member means, averaged here),
    `leadtime_month`, and the format;
  - the variable's name and units (expected: a mean rate in m/s, which becomes
    mm per month by multiplying by the seconds in that month and by 1000), and
    the grid spacing;
  - the date each start month is published on CDS (expected around the 13th),
    the licence and the citation.

  If a hindcast year or start month is missing, record it and stop if more than
  a few years are affected. Time one request and estimate the full download.

  Add `pipeline/dropre_pipeline/district_seas5.py`. It requests, with
  `refresh.cds_client()`, the August start (lead months covering September to
  December) and the February start (lead months covering March to May) for each
  year. It saves the raw files under `data/raw/seas5/` (gitignored) with a
  tracked `manifest.csv` row per request, as the CCI folder does. It sums each
  season's months into a season total (mm) and averages it to the 30 districts
  with the shared cell-weighting helpers that `district_cci_sm.py` uses
  (`district_era5land.grid_from_coords`, `district_rainfall.build_weights`). The
  grid is coarse, so check that every district gets a weight and record how
  many grid cells cover Rwanda.

  Write `data/processed/seas5_district_season.csv` (4 decimals, atomic write)
  with columns `district, season, year, start_month, rain_mm, system`.
  Rerunning it fetches only (season, year) pairs not already stored
  (resumable). Add the paths to `paths.py`.
  **Done when:**
  - unit tests on a small synthetic grid cover the rate-to-mm conversion
    (including month lengths and February 29), the choice of lead months for
    each season, the season sum, the district averaging, and the request
    fields (with a fake CDS client);
  - the real run writes all 30 districts for Season A and Season B of every
    year from 1981 to the latest published start;
  - the command prints the year range and any missing (season, year).

- [x] **2. Feature.** In `features.py`:
  - Add source `seas5` to `LAG_DAYS` with the release-day evidence from step 1.
    A forecast started in month M is known on day 1 of M plus that lag (an
    August start becomes known in mid-August), not at a month end. Add a small
    helper for this; `check_known` still guards it.
  - Give `build_features` an optional `seasonal` table (default `None`), next to
    `satellite_soil`. When it is given, each district-season-year gets
    `seas5_rain_anomaly`: the season's forecast total as a z-score per district
    and season against the reference years only (same minimum count and
    zero-spread rules as `soil_anomaly`). Its `known_at` is the release date,
    and the value is NaN when the forecast is missing or not known by the issue
    date. When the table is `None`, no `seas5_rain_anomaly` rows are made.
  - Append `"seas5_rain_anomaly"` to `CANDIDATE_FEATURES`, outside
    `FEATURE_NAMES`.
  - The `features` command passes the table when the file exists, and prints
    only the candidates whose tables were found.
  **Done when:** tests show that:
  - the August start is used for Season A and the February start for Season B;
  - `known_at <= issue_date`, and a release after the issue date gives NaN;
  - the anomaly uses only the reference years;
  - `None` produces no candidate rows;
  - every existing feature value, including `cci_sm_anomaly`, is unchanged with
    or without the table.

  All existing tests pass, with the `features` command tests patched so they
  never read the real tables.

- [x] **3. Comparison.** Pass `seasonal` through `evaluation.cross_validate` to
  `build_features`. In `extra_inputs.py`:
  - Map each candidate to its file (`INPUT_FILES`) and to its `build_features`
    argument.
  - Add `needed_inputs(candidate)`: the candidate plus every extra input in
    `random_forest.rf_features` for either season.
  - Have `main` read all of those tables and pass them on.
  - A missing table exits 1 with a message that names the file.

  Run `python -m dropre_pipeline.extra_inputs seas5_rain_anomaly` and commit
  `data/evaluation/extra_inputs.json`. The `cci_sm_anomaly` entry must be byte
  for byte unchanged.
  **Done when:**
  - tests show Season B's "current" forest in this comparison includes
    `cci_sm_anomaly`, that `needed_inputs` is correct, and that a missing
    seasonal or CCI table gives exit 1;
  - the existing `extra_inputs` and `evaluation` tests pass;
  - the real run completes, prints the table and decision, and writes only the
    `seas5_rain_anomaly` entry.

- [x] **4. Apply the result to the model** (only if the forecast is kept for at
  least one season; otherwise record "dropped" in the README and skip to
  step 6).
  - Add `seas5_rain_anomaly` to `KEPT_EXTRA_FEATURES` for the kept season(s).
  - Have `evaluation.py` and `forecast.py` read the seasonal table and pass it
    on.
  - Have `forecast.py` fail with a clear message naming
    `python -m dropre_pipeline.district_seas5` when the season's forecast is
    missing, as it does for CCI.
  - Rerun `python -m dropre_pipeline.evaluation` and commit the new
    `evaluation_results.json`. This can change `has_skill` and the numbers on
    the track-record page; note any change in the README.
  **Done when:** tests show the forest uses the candidate only for the kept
  season(s), a forecast for a kept season reads it, and a missing forecast fails
  clearly. The evaluation rerun's forest scores match the comparison run's
  `random_forest+seas5_rain_anomaly` scores for the kept season(s).

- [x] **5. Keep the data current** (only if step 4 ran). Extend `refresh.py`
  so the scheduled refresh also downloads any kept-season forecast whose
  release date has passed and which is not yet stored. Keep the existing
  all-or-nothing rule: nothing is written unless every source downloaded and
  the new rows cover all 30 districts. Credentials stay `CDS_API_URL` /
  `CDS_API_KEY`. The scheduled job already runs refresh before issuing on 31
  August and the last day of February, after the mid-month release.
  **Done when:** refresh tests with a fake CDS client cover adding a newly
  released start, skipping one that is not yet released, and the all-or-nothing
  rule; the existing refresh tests pass.

- [x] **6. Document.** Add README sections for the SEAS5 table (source,
  licence and citation, request, systems and periods, units, coarse grid,
  release-date evidence, and hindcast versus real-forecast ensemble sizes), the
  `seas5_rain_anomaly` feature and the result (both Brier scores and BSS per
  season and target, and the decision). Update the Features list and the Extra
  inputs section and, if step 4 ran, the model comparison table and the "Issue a
  forecast" inputs.
  **Done when:** the README states the decision with the numbers from
  `extra_inputs.json`, and `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/district_seas5.py` (new), `paths.py`
- `pipeline/dropre_pipeline/features.py`, `evaluation.py` (`cross_validate`),
  `extra_inputs.py`
- If kept: `random_forest.py` (`KEPT_EXTRA_FEATURES`), `evaluation.py` (`main`),
  `forecast.py`, `refresh.py`, and `calibration.py` only if it reads tables
  itself
- `pipeline/tests/` (new `test_district_seas5.py`; extend features,
  extra_inputs, evaluation and, if kept, random_forest/forecast/refresh tests)
- `data/processed/seas5_district_season.csv`, `data/raw/seas5/manifest.csv`,
  `data/evaluation/extra_inputs.json` (tracked); raw files are gitignored by the
  existing `data/raw/**` rule
- `pipeline/README.md`

## Data / contracts

- **SEAS5 district table** (`seas5_district_season.csv`): `district` (the
  `shapeName` used by every table), `season` (`A`/`B`), `year` (int, the year of
  the rains, as in the labels), `start_month` (int: 8 for A, 2 for B),
  `rain_mm` (float, the ensemble-mean forecast total for the season's rain
  months: September to December for A, March to May for B, as in
  `drought_labels.SEASONS`), and `system` (str, the SEAS5 system used). One row
  per district, season and year. Atomic write.
- **Feature row:** `seas5_rain_anomaly` in the existing long `FeatureRow` format.
  `known_at` is the release date of that year's start, always `<= issue_date`.
- **`extra_inputs.json`:** adds a `seas5_rain_anomaly` entry in 22a's existing
  shape. Other entries are untouched.
- The forecast file columns, the API and the evaluation JSON schema do not
  change. `model_version` stays the git commit.

## Testing

`python -m pytest` from `pipeline/` (255 tests passed on `main` earlier in this
session). New logic gets unit tests on small synthetic inputs, and tests never
call CDS (fake client, as in `test_refresh.py`). The real download, the
comparison run and, if the forecast is kept, the evaluation rerun are run by
hand, and their outputs are committed; step 1 estimates the download time. No
frontend or browser tests: nothing user-facing changes, except the evaluation
numbers if the forecast is kept.

## Notes for the AI

- **Leakage.** The release-date lag must come from step 1's evidence. Hindcasts
  (1981-2016) were run later with the same model, which is the standard way to
  evaluate a seasonal system; there is no other way to get them. Say so in the
  README.
- **Hindcast versus real forecasts.** The hindcasts have fewer members (about
  25) than the real forecasts (about 51). The ensemble mean is used so the two
  periods stay comparable; record the sizes. Do not bias-correct.
- **Coarse grid.** At about 1 degree, several districts share cells. That is
  expected; the weights still give each district a value.
- **Same rows.** Both forests come from one `cross_validate` call with a fixed
  `random_state`, and the decision is mechanical. Do not tune anything to make
  the candidate win.
- **App impact.** If the forecast is kept, `has_skill` and the track-record page
  change, because they read `evaluation_results.json`. Say so in the handoff.
- **Field names.** CDS field names and system numbers may differ from the names
  above; follow the dataset page and record what was used.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13387,"specSha256":"c49db817eb84ec80acb0b09e8f416763096471390f87f39c3df44a112520534f","branch":"refs/heads/feature/seasonal-forecasts","head":"0192c7ebd632bb8ebba45ec2b15dbff59fbf23ce","baseRef":"refs/heads/main","baseCommit":"0192c7ebd632bb8ebba45ec2b15dbff59fbf23ce","sourceTree":"031ed3a8bbb2d1d817442ff8f4af6076a4fac23f","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```sh
cd pipeline
python -m dropre_pipeline.district_seas5
```

Expected (until the February 2027 start is released on 14 February 2027):

```
Wrote 2760 rows (30 districts) to ...\data\processed\seas5_district_season.csv
  Season A: 1981 to 2026
  Season B: 1981 to 2026
Missing (season, year): none
```

This proves: the SEAS5 district table is complete for 1981-2026 and the command is resumable (nothing is downloaded, and the file is rewritten unchanged).
