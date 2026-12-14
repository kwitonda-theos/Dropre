# Feature: Random Forest

**From build-plan:** feature 12
**Build attempt:** 1
**Branch:** feature/random-forest
**Status:** verified

## Goal

Add the first real model: a Random Forest that gives drought probabilities per
district, season and year for both targets (`moderate`, `severe`). Its
hyperparameters are tuned by year-blocked cross-validation inside the training
years of each outer fold, so the held-out block never influences the choice. It
plugs into #11's `cross_validate` and is scored next to the three baselines in
`data/evaluation/evaluation_results.json`.

## In scope

- **Model:** scikit-learn `RandomForestClassifier`, one per season and target,
  pooled over districts like the logistic baseline.
  - **Inputs:** all ten `features.FEATURE_NAMES`. Trees tolerate the SPI/SPEI
    near-duplicates.
  - Missing values are handled natively. `RandomForestClassifier` accepts NaN
    since scikit-learn 1.4, and the pinned version is 1.9.1.
  - Fixed `random_state=0` and `n_estimators=300`.
- **Tuning inside training years only:** for each outer fold, season and target,
  `GridSearchCV` runs on the training rows alone.
  - Its `cv` is an explicit list of (train, validation) index pairs, built from
    consecutive 5-year blocks of the training years (`year_blocks`). That is
    8 inner folds when one outer block is held out.
  - Scoring is `neg_brier_score`, the same score the evaluation uses.
  - The grid is `min_samples_leaf` in {50, 100, 200} × `max_depth` in
    {3, 5, None}, with `max_features="sqrt"`, which is 9 candidates. This was
    revised at review, with the user's approval: the first grid (leaf
    {5, 20, 50} × `max_features` {sqrt, 0.5}) chose its largest leaf, and the
    forest scored below the historical rate.
  - With `refit=True`, the best candidate is refit on all the training rows, and
    then predicts the test rows.
- **Predictor:** `predict_random_forest(table, train_years, test_years)` returns
  the long `PREDICTION_COLUMNS` table with `model = "random_forest"`. Test rows
  with an empty label are left out, as in `predict_baselines`.
- **Evaluation command:** `python -m dropre_pipeline.evaluation` scores the
  baselines and the Random Forest in one run, with one combined predictor. The
  JSON gains `random_forest` results in the existing shape: 4 models × 2 seasons
  × 2 targets × 36 scopes = 576 results.
- **Move `year_blocks`:** `year_blocks` and `BLOCK_YEARS` move from
  `evaluation.py` to `baselines.py`, which already holds the shared model inputs
  (`KEYS`, `TARGETS`, `model_table`). This avoids a circular import between
  `evaluation` and `random_forest`. `evaluation.py` imports them back, so
  `evaluation.year_blocks` still resolves.
- README: a Random Forest section, and the Evaluation section's model list, row
  count and run time updated.

## Out of scope

- XGBoost and the RF vs XGBoost comparison (#13).
- Calibration, tiers, and hit/miss/false-alarm counts (#14).
- Training a final model on all years and saving it to `models/`. The scheduled
  job that issues forecasts does that (#17). This feature only evaluates.
- District identity or historical rate as an input (see Notes).
- Persisting or printing the chosen hyperparameters per fold (see Notes).
- Feature importance, plots, any backend or frontend work.
- Rebuilding features inside inner folds (see Notes).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit.

## Build steps

- [x] **1. Random Forest predictor with inner tuning.**
  - Move `year_blocks` and `BLOCK_YEARS` to `baselines.py` and import them in
    `evaluation.py`. Existing tests stay green unchanged.
  - Create `pipeline/dropre_pipeline/random_forest.py` with:
    - `RF_FEATURES`, which is `FEATURE_NAMES`
    - `PARAM_GRID`
    - `inner_splits(train) -> list[tuple[np.ndarray, np.ndarray]]`: positional
      index pairs over the training rows, one per training-year block
    - `fit_random_forest(train, label) -> fitted GridSearchCV`
    - `predict_random_forest(table, train_years, test_years)`
  - Only the training rows with a known label go into tuning. Raise
    `ValueError` naming the season and target when those labels have a single
    class, as `baselines.logistic` does.
  - Add `pipeline/tests/test_random_forest.py`, using small synthetic tables.

  Done when tests show:
  - `inner_splits` covers each training row exactly once as validation, and
    every split's years are drawn only from the training years.
  - Flipping the labels of the test years, or changing their features, leaves
    every other test row's prediction and the chosen `best_params_` unchanged.
    The held-out block never reaches tuning.
  - The output has one row per labelled test row per target, `model` is
    `random_forest`, and every probability is in [0, 1], including a row with
    NaN inputs.
  - Two calls on the same input give identical probabilities.
  - Single-class training labels raise `ValueError`.

  `python -m pytest` passes.
- [x] **2. Command, results and docs.** In `evaluation.py`, add a predictor that
  concatenates `predict_baselines` and `predict_random_forest`, and pass it to
  `cross_validate` in `main()`. Update the README.

  Done when:
  - `python -m dropre_pipeline.evaluation` writes 576 results.
  - The baseline results are byte-identical to before. Check this by diffing the
    non-`random_forest` entries.
  - A second run leaves `git diff data/evaluation` empty.
  - The printed overall table and the run time are pasted in the review handoff.
  - `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/random_forest.py`: new
- `pipeline/dropre_pipeline/baselines.py`: gains `year_blocks` and `BLOCK_YEARS`
- `pipeline/dropre_pipeline/evaluation.py`: imports them, plus the combined
  predictor in `main()`
- `pipeline/tests/test_random_forest.py`: new
- `pipeline/README.md`: Random Forest section; Evaluation section updated
- `data/evaluation/evaluation_results.json`: regenerated (tracked)
- `data/features/predictions_blocked.csv`: regenerated (gitignored)

## Data / contracts

- `evaluation_results.json` keeps #11's shape exactly. Only new entries are
  added, with `model_version: "random_forest"`, sorted with the rest by
  `model_version, season, target, scope`, then district or decade. #11's
  determinism rule still holds: no timestamps, 4-decimal floats, and
  byte-identical reruns.
- `predictions_blocked.csv` gains `random_forest` rows in the same columns.
- No new dependency. scikit-learn 1.9.1 is already pinned.

## Testing

- `python -m pytest` from `pipeline/`. The baseline at spec time is 119 passed.
- New tests use small synthetic tables (a few districts, about 15-20 years). Use
  a smaller grid or fewer trees in tests through a parameter or monkeypatch, to
  keep them fast. Use no real data files.
- The real-data run in step 2 is evidence, not a test. Report it as observed.

## Notes for the AI

- Reuse `baselines.KEYS`, `TARGETS`, `model_table` and the
  `predict_baselines` output shape, plus `evaluation.PREDICTION_COLUMNS`.
  Mirror `predict_baselines`' loop over seasons and targets.
- Build the inner `cv` from `year_blocks(train_years)` over the known-label
  training rows. Use positional indices (`np.flatnonzero`) after any filtering,
  never DataFrame index labels.
- **Determinism:** `random_state=0` on the forest. Any `n_jobs` value is fine,
  because a fixed `random_state` gives identical forests. Byte-identical reruns
  are required.
- **Inner-fold feature reference years:** inner folds reuse the outer fold's
  features, which were fitted on all outer training years, so an inner
  validation year sits inside its own SPI reference period. This only affects
  hyperparameter choice, never the held-out block. It follows #11's contract
  that a predictor tunes on the rows it is given. Say so in the README.
- **No district input:** the forest sees the same climate and index features
  for every district, as the logistic baseline does. SPI is already
  standardized per district. Adding the district's training-years rate as a
  feature is a reversible modelling choice left for later, for example #22.
  Mention it in the handoff if RF skill is below the historical rate.
- **Runtime:** expect about 36 searches per outer fold × 9 folds, each 6
  candidates × 8 inner fits, on about 1,200 rows. Measure and report it. If the
  command takes over about 10 minutes, stop at review and report it, rather
  than silently shrinking the grid.
- Chosen hyperparameters are not persisted. The tests prove that tuning uses
  only training rows. If the reviewer wants them visible, adding a field to the
  JSON is a contract change for a later decision.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9025,"specSha256":"309df73011ef6658d635f382972f9527ec366edef862e0eafca429283f9832ac","branch":"refs/heads/feature/random-forest","head":"0c466904eb1492aef88f700e73883b029ff8adcf","baseRef":"refs/heads/main","baseCommit":"0c466904eb1492aef88f700e73883b029ff8adcf","sourceTree":"5ccdba912508a112723a51d0a484c3578d28f664","landing":"local-merge","absentOptional":[]} -->

## Try it now

Show the Random Forest overall scores in the tracked results file, from the project root:

```
python -c "import json;[print(r['season'],r['target'],r['brier'],r['brier_skill_score']) for r in json.load(open('data/evaluation/evaluation_results.json'))['results'] if r['model_version']=='random_forest' and r['scope']=='overall']"
```

Expected:

```
A moderate 0.1166 0.0287
A severe 0.0661 0.0361
B moderate 0.1389 -0.0123
B severe 0.0798 -0.0028
```

`cd pipeline && python -m dropre_pipeline.evaluation` regenerates the file (about 20 minutes or more; it prints the same overall table).

This proves: the tuned Random Forest is scored next to the baselines in the shared evaluation file, above the historical rate in Season A and just below it in Season B.
