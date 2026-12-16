# Feature: Calibration and tiers

**From build-plan:** feature 14
**Build attempt:** 1
**Branch:** feature/calibration-and-tiers
**Status:** verified

## Goal

Calibrate the tuned Random Forest's probabilities inside the training years and
score the calibrated model next to the others. Turn any probability into a risk
tier (Normal, Watch, Alert, Warning), relative to the district's historical rate,
using provisional thresholds kept in a settings file. Fill the hits, misses,
false alarms and correct negatives that the evaluation has left empty until now.
Give later features (#17, #19, #20) one rule for whether the model has skill, so
that the historical rate can be shown where it does not.

## In scope

- **Calibration:** a calibrated Random Forest, `model = "random_forest_calibrated"`.
  - Per season and target, the tuned forest from `random_forest.fit_random_forest`
    supplies `best_params_`.
  - These are wrapped as
    `CalibratedClassifierCV(RandomForestClassifier(n_estimators=N_ESTIMATORS,
    random_state=RANDOM_STATE, **best_params), method="sigmoid",
    cv=inner_splits(known), ensemble=False)`.
  - Calibration therefore uses out-of-fold predictions from the same 5-year
    inner blocks of the training years. The held-out block never reaches it.
  - Sigmoid (Platt) is chosen over isotonic because there are only about 45
    years per season.
- **One forest search, two outputs:** a new predictor,
  `predict_random_forest_models(table, train_years, test_years)`, runs the grid
  search once per season and target. It returns both the `random_forest` rows
  (from the search's refit forest, unchanged from today) and the
  `random_forest_calibrated` rows. `evaluation.predict_all_models` uses it in
  place of `predict_random_forest`, so the forest is not tuned twice.
- **Settings file** `pipeline/tiers.json`, tracked in git and read with the
  standard-library `json`:

  ```json
  {
    "tier_target": "moderate",
    "thresholds": {"Watch": 1.5, "Alert": 2.0, "Warning": 3.0},
    "drought_call_tier": "Alert"
  }
  ```

  These values are provisional. Final thresholds are agreed with users after
  this feature (a build-plan milestone).
- **Tier rule** (decided at spec review):
  - **Reference rate:** the district's historical rate for that season and
    target over the training years, which is the `historical_rate` baseline's
    probability. Where that is 0, use the season-wide rate: the mean of all
    districts' historical rates for the same season, target and training years.
  - **Ratio:** probability divided by the reference rate. The tier is the
    highest tier whose multiplier is ≤ the ratio. Below the lowest multiplier
    the tier is `Normal`.
  - **Map tier:** the map uses the tier of the `tier_target` (moderate)
    probability. Severe probabilities still get tiers in the evaluation, for the
    counts below.
- **Hits and misses** (decided at spec review): a row is a *drought call* when
  its tier is at or above `drought_call_tier` (Alert). In every evaluation
  result, for every model, scope and target:
  - `hits` = calls with a drought
  - `false_alarms` = calls without one
  - `misses` = droughts without a call
  - `correct_negatives` = the rest

  The historical-rate model has a ratio of 1 by construction, so it never makes
  a call. Its counts show that honestly.
- **Skill rule** (decided at spec review): `has_skill(results, model, season,
  target) -> bool` is true when that model's `overall` `brier_skill_score` is
  above 0. It is decided per season and target, not per district. This feature
  defines and tests the rule. #17 applies it to issued forecasts.
- **Evaluation command:** `python -m dropre_pipeline.evaluation` adds
  `random_forest_calibrated` results: 6 models × 2 seasons × 2 targets × 36
  scopes = 864 results. All four count fields are filled for every result.
- README: a Calibration and tiers section, covering the settings file, the tier
  and call rules, the skill rule with its current values per season and target,
  and the calibrated row in the comparison table. Update the Evaluation text
  that says the counts are null.

## Out of scope

- Probability ranges (`prob_low`, `prob_high`). They belong with #17/#19.
- Writing or archiving forecasts, training on all years, or saving to `models/`
  (#17).
- Calibrating XGBoost or the baselines.
- Isotonic calibration, or choosing between calibration methods by score.
- Per-district skill decisions, and substituting the historical rate in the
  evaluation counts. The counts score each model's own tiers. How the track
  record presents no-skill seasons is #20's decision.
- Suggested-action text, tier colours or UI (#18, #19).
- Any backend or frontend change, and any change to `EvaluationResult` field
  names or meaning beyond filling the four count fields.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit.

## Build steps

- [x] **1. Tier settings and rules.**
  - Add `pipeline/tiers.json` with the values above.
  - Create `pipeline/dropre_pipeline/tiers.py`. It holds:
    - `TIERS = ("Normal", "Watch", "Alert", "Warning")`
    - `TIERS_FILE` (add the path to `paths.py`)
    - `load_settings(path=TIERS_FILE) -> dict`. It raises `ValueError` with a
      clear message for these cases: a missing key, an unknown tier name,
      multipliers that are not positive and strictly increasing from Watch to
      Warning, an unknown `tier_target` (not in `baselines.TARGETS`), or an
      unknown `drought_call_tier`.
    - `reference_rates(district_rate, season_rate) -> np.ndarray`: the zero
      fallback. It raises `ValueError` when both rates are 0.
    - `assign_tiers(probability, reference, settings) -> np.ndarray` of tier
      names.
    - `is_drought_call(tiers, settings) -> np.ndarray[bool]`.
    - `has_skill(results, model, season, target) -> bool`. It raises
      `ValueError` when there is no matching overall result, and treats a null
      skill score as no skill.
  - Add `pipeline/tests/test_tiers.py`.

  Done when tests show:
  - The ratio exactly at a multiplier gets that tier: 1.5× is Watch, 2× is
    Alert, 3× is Warning, and just below 1.5× is Normal.
  - A zero district rate uses the season rate. Both being zero raises.
  - Each malformed settings case raises `ValueError`, and the shipped
    `tiers.json` loads.
  - Calls are Alert and Warning only.
  - `has_skill` returns true for a positive skill score, false for 0, a
    negative score or null, and raises when there is no result.

  `python -m pytest` passes.
- [x] **2. Calibrated Random Forest.**
  - Create `pipeline/dropre_pipeline/calibration.py` with:
    - `MODEL = "random_forest_calibrated"`
    - `fit_calibrated(train, label, best_params) -> CalibratedClassifierCV`
    - `predict_random_forest_models(table, train_years, test_years)`
  - Reuse `random_forest.fit_random_forest`, `inner_splits`, `RF_FEATURES`,
    `N_ESTIMATORS` and `RANDOM_STATE`.
  - Add `pipeline/tests/test_calibration.py` with a small grid and fewer trees
    patched in, as `test_random_forest.py` does.

  Done when tests show:
  - The `random_forest` rows equal `predict_random_forest`'s output on the same
    input.
  - Flipping the test years' labels, or changing their features, leaves the
    other test rows' calibrated probabilities unchanged.
  - The output has one row per labelled test row, target and model. Every
    probability is in [0, 1], including a row with NaN inputs.
  - Two calls on the same input give identical output.
  - Single-class training labels raise `ValueError`.

  `python -m pytest` passes.
- [x] **3. Evaluation, counts and docs.**
  - In `evaluation.py`, `predict_all_models` uses
    `predict_random_forest_models`.
  - `score` loads the tier settings once. It builds each row's reference rate
    from the `historical_rate` prediction for the same district, season, year
    and target. The season rate is the mean of `historical_rate` over the rows
    with the same season, target and year, which are the same fold and training
    years.
  - `score` assigns tiers to every model's probabilities and fills the four
    counts at every scope.
  - Update the module docstring and the README.

  Done when:
  - Focused tests in `test_evaluation.py`, on a small hand-built predictions
    table, show the four counts per result. Their sum equals `n`, and
    `historical_rate` has 0 hits and 0 false alarms.
  - `python -m dropre_pipeline.evaluation` writes 864 results.
  - For every non-`random_forest_calibrated` entry, the fields other than the
    four counts are byte-identical to the committed file.
  - A second run leaves `git diff data/evaluation` empty.
  - The printed overall table, with the calibrated row, and the run time are
    pasted in the review handoff. Also paste the overall reliability bins for
    the raw and calibrated forest, and `has_skill` for each season and target
    of `random_forest_calibrated`.
  - `python -m pytest` passes.

## Files / areas

- `pipeline/tiers.json`: new, tracked
- `pipeline/dropre_pipeline/paths.py`: `TIERS_FILE`
- `pipeline/dropre_pipeline/tiers.py`: new
- `pipeline/dropre_pipeline/calibration.py`: new
- `pipeline/dropre_pipeline/evaluation.py`: predictor swap, tiers and counts in
  `score`, and the docstring
- `pipeline/tests/test_tiers.py`, `pipeline/tests/test_calibration.py`: new
- `pipeline/tests/test_evaluation.py`: count tests
- `pipeline/README.md`
- `data/evaluation/evaluation_results.json`: regenerated (tracked)
- `data/features/predictions_blocked.csv`: regenerated (gitignored)

## Data / contracts

- **`evaluation_results.json`:** same shape. It adds the
  `random_forest_calibrated` entries, sorted with the rest. `hits`, `misses`,
  `false_alarms` and `correct_negatives` become non-negative integers summing
  to `n` in every result. No timestamps, 4-decimal floats, byte-identical
  reruns. The top-level keys are unchanged. The settings are not copied into
  the JSON. The README states which `tiers.json` values produced the committed
  counts.
- **`tiers.json`:** the keys above. Tier names are exactly `Watch`, `Alert`,
  `Warning`, and `Normal` is implicit. Multipliers are floats compared with
  `ratio >= multiplier`. `tier_target` is a key of `baselines.TARGETS`.
  `drought_call_tier` is one of the three named tiers.
- `predictions_blocked.csv` gains `random_forest_calibrated` rows in the same
  columns.
- No new dependency. `CalibratedClassifierCV` is in the pinned scikit-learn
  1.9.1.

## Testing

- `python -m pytest` from `pipeline/`. The baseline at spec time is 131 passed,
  observed at the #13 completion on the same code.
- New tests use small synthetic tables and hand-built prediction tables, with
  no real data files. The real-data run in step 3 is evidence, not a test.

## Notes for the AI

- **`ensemble=False`:** `CalibratedClassifierCV` gets its calibration data from
  `cross_val_predict` over `inner_splits`, which partition the training rows
  (each row validated once). It then fits the base forest on all of the known
  training rows. Pass the forest with `n_jobs` unset and give the calibrator
  `n_jobs=-1`, mirroring #12's determinism note.
- **The raw forest rows must not change.** Take them from the search's
  `predict_proba`, exactly as `predict_random_forest` does today. Keep
  `predict_random_forest` and its tests as they are.
- **Season rate:** "the same season, target and year" identifies one fold, so
  every district's `historical_rate` there comes from the same training years.
  Their mean is the all-district rate the user chose. Do not recompute rates
  from labels in `score`.
- **Runtime:** calibration adds about 9 forest fits per search (8 inner plus 1
  refit) to the 72 the grid already does, so expect roughly +15 % over #13's
  13-20 minutes. Report it. If it is over about 30 minutes in total, stop at
  review rather than cutting work.
- If calibration makes the Brier score worse in a season or target, report it
  plainly with the reliability bins. Do not switch methods without review.
- `has_skill` is a pure function over the results list. Nothing in this feature
  writes a skill flag to a file.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12564,"specSha256":"5032dd0dffecec783f48b44bafaef85549f7c8aa9a22f1e776aea542223ab23a","branch":"refs/heads/feature/calibration-and-tiers","head":"270c9e149244e0f67178888d9522090363e1f3d3","baseRef":"refs/heads/main","baseCommit":"270c9e149244e0f67178888d9522090363e1f3d3","sourceTree":"14648eb54034f742691a95b685a8cac803d774b1","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```
python -c "import json;[print(r['season'],r['target'],r['hits'],r['misses'],r['false_alarms'],r['correct_negatives'],r['brier_skill_score']) for r in json.load(open('data/evaluation/evaluation_results.json'))['results'] if r['model_version']=='random_forest_calibrated' and r['scope']=='overall']"
```

Expected:

```
A moderate 14 166 65 1105 0.0041
A severe 19 77 134 1120 0.0192
B moderate 3 203 26 1088 -0.0613
B severe 8 103 73 1136 -0.0254
```

This proves: the calibrated forest is scored with Alert-or-above drought calls counted as hits, misses, false alarms and correct negatives. Calibration scored below the raw forest in all four season/target scores (sigmoid slopes inverted in 7 of 9 Season B folds); the raw forest is the candidate for #17.
