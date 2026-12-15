# Feature: XGBoost

**From build-plan:** feature 13
**Build attempt:** 1
**Branch:** feature/xgboost
**Status:** verified

## Goal

Add the second model: gradient-boosted trees (XGBoost) that give drought
probabilities per district, season and year for both targets (`moderate`,
`severe`). Like #12, it is tuned only inside the training years of each outer
fold. It is scored in the same year-blocked evaluation, next to the Random Forest
and the three baselines, so all five models can be compared on the same
out-of-sample rows.

## In scope

- **Model:** `xgboost.XGBClassifier` (scikit-learn API), one per season and
  target, pooled over districts, as the Random Forest is.
  - **Inputs:** all ten `features.FEATURE_NAMES`. XGBoost handles NaN natively.
  - **Fixed settings:** `objective="binary:logistic"`, `tree_method="hist"`,
    `n_estimators=200`, `learning_rate=0.05`, `subsample=0.8`,
    `colsample_bytree=0.8`, `random_state=0`, `n_jobs=1`.
  - **Grid:** `max_depth` in {1, 2, 3} × `min_child_weight` in {10, 50}, which is
    6 candidates. Trees are shallow and strongly regularized because there are
    only about 45 independent years per season, the same reason the forest's
    grid was moved to large leaves in #12.
- **Tuning inside training years only:** same scheme as #12.
  - `GridSearchCV` runs on the known-label training rows, with
    `cv=random_forest.inner_splits(known)` (5-year blocks of the training years).
  - Scoring is `neg_brier_score`, with `refit=True` and `error_score="raise"`.
  - Single-class training labels raise `ValueError` naming the season and target.
- **Predictor:** `predict_xgboost(table, train_years, test_years)` returns the
  long `OUTPUT_COLUMNS` table with `model = "xgboost"`. Test rows with an empty
  label are left out.
- **Comparison:** `predict_all_models` in `evaluation.py` adds `predict_xgboost`.
  The JSON gains `xgboost` results in the existing shape: 5 models × 2 seasons ×
  2 targets × 36 scopes = 720 results. Every model's Brier score is computed on
  the same rows, so XGBoost vs Random Forest is a direct comparison of the
  `brier` and `brier_skill_score` fields. The printed overall table already lists
  every model.
- README: an XGBoost section, and in the Evaluation section the model list,
  result count and run time. Add a short **Model comparison** table: overall
  Brier and BSS for all five models per season and target, copied from the run.

## Out of scope

- Choosing the model that goes forward to calibration. This feature reports the
  comparison; #14 decides, and the handoff gives a recommendation.
- Calibration, tiers, and hit/miss/false-alarm counts (#14).
- A significance test or a skill score against the Random Forest in the JSON.
  The `baseline` field stays `historical_rate`. Adding a second reference would
  change the EvaluationResult contract.
- Early stopping, feature importance, SHAP, or plots.
- Training a final model on all years and saving it to `models/` (#17).
- District identity as an input (as in #12), and new inputs (#22).
- Any change to the Random Forest or baseline code or results.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit.

## Build steps

- [x] **1. XGBoost predictor with inner tuning.**
  - Create `pipeline/dropre_pipeline/xgboost_model.py`. Do not name it
    `xgboost.py`, which would shadow the library. It holds:
    - `MODEL = "xgboost"`, `XGB_FEATURES` (which is `FEATURE_NAMES`),
      `N_ESTIMATORS`, `RANDOM_STATE`, `PARAM_GRID`
    - `fit_xgboost(train, label) -> fitted GridSearchCV`
    - `predict_xgboost(table, train_years, test_years)`
  - Reuse `random_forest.inner_splits`, and `baselines.KEYS`, `OUTPUT_COLUMNS`
    and `TARGETS`. Mirror `fit_random_forest` and `predict_random_forest`.
  - Add `pipeline/tests/test_xgboost_model.py`, using small synthetic tables and
    a monkeypatched small grid and fewer trees, as `test_random_forest.py` does.

  Done when tests show:
  - Flipping the labels of the test years, or changing their features, leaves
    the chosen `best_params_` unchanged. The held-out block never reaches tuning.
  - The output has one row per labelled test row per target, `model` is
    `xgboost`, and every probability is in [0, 1], including a row with NaN
    inputs.
  - Two calls on the same input give identical probabilities.
  - Single-class training labels raise `ValueError`.

  `python -m pytest` passes.
- [x] **2. Command, comparison and docs.** Add `predict_xgboost` to
  `predict_all_models`, and update the `evaluation.py` docstring and the README.

  Done when:
  - `python -m dropre_pipeline.evaluation` writes 720 results.
  - The non-`xgboost` results are byte-identical to before. Check this by
    diffing those entries against the committed file.
  - A second run leaves `git diff data/evaluation` empty.
  - The printed overall table and the run time are pasted in the review
    handoff, with the README comparison table filled in from that run.
  - `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/xgboost_model.py`: new
- `pipeline/dropre_pipeline/evaluation.py`: `predict_all_models` and docstring
- `pipeline/tests/test_xgboost_model.py`: new
- `pipeline/README.md`: XGBoost section, Evaluation section and comparison table
- `data/evaluation/evaluation_results.json`: regenerated (tracked)
- `data/features/predictions_blocked.csv`: regenerated (gitignored)

## Data / contracts

- `evaluation_results.json` keeps #11's shape exactly. Only new entries are
  added, with `model_version: "xgboost"`, sorted with the rest by
  `model_version, season, target, scope`, then district or decade. Determinism
  rule: no timestamps, 4-decimal floats, byte-identical reruns.
- `predictions_blocked.csv` gains `xgboost` rows in the same columns.
- No new dependency. `xgboost==3.4.1` is already pinned in
  `pipeline/requirements.txt` and installed (checked at spec time).

## Testing

- `python -m pytest` from `pipeline/`. The baseline at spec time is 125 passed
  (about 2 minutes).
- New tests use small synthetic tables (a few districts, about 15-20 years),
  with the `table()` pattern from `test_random_forest.py`. Use no real data
  files.
- The real-data run in step 2 is evidence, not a test. Report it as observed.

## Notes for the AI

- **Determinism:** `random_state=0` fixes `subsample` and `colsample_bytree`.
  Keep `n_jobs=1` on the estimator and `n_jobs=-1` on `GridSearchCV`, as the
  forest does, so reruns are bit-identical. If two runs differ, stop and report
  it. Do not drop subsampling silently.
- XGBoost needs numeric columns. The feature columns are float. Pass labels as
  `int`, as `fit_random_forest` does.
- `min_child_weight` is a sum of the hessian, `p(1-p)`. At base rates of about
  10-15 %, 10 is roughly 80 rows and 50 is about 400 rows per leaf.
- **Runtime:** 36 searches × 6 candidates × 8 inner folds, with 200 shallow
  trees on about 1,200 rows, should add only minutes to the about 20 minutes
  the forest already takes. Measure the whole command and report it. If
  XGBoost alone adds more than about 10 minutes, stop at review and report it,
  rather than shrinking the grid.
- **Grid edges:** if most folds would pick an edge of the grid, that is worth a
  sentence in the handoff, the same way #12's first grid was revised. Chosen
  parameters are not persisted. Any grid change is the reviewer's call.
- Inner folds reuse the outer fold's features, as in #12. Say so in the README
  by referring to the Random Forest note rather than repeating it.
- In the handoff, recommend which model #14 should calibrate. Base it on the
  overall Brier per season and target, and point out where persistence or the
  historical rate still matches or beats both tree models.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8071,"specSha256":"24e4afd1bb070df4eed3c3f8855f0c63cda33917bfdfa0fddb6f623315eec8fc","branch":"refs/heads/feature/xgboost","head":"44a95378393cecd31d47a43865ad2d665c73afc5","baseRef":"refs/heads/main","baseCommit":"44a95378393cecd31d47a43865ad2d665c73afc5","sourceTree":"fd4d8bc602c82682e212c5ef4549da9e08e7d53b","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```
python -c "import json;[print(r['season'],r['target'],r['brier'],r['brier_skill_score']) for r in json.load(open('data/evaluation/evaluation_results.json'))['results'] if r['model_version']=='xgboost' and r['scope']=='overall']"
```

Expected:

```
A moderate 0.1193 0.0061
A severe 0.0672 0.0201
B moderate 0.153 -0.1154
B severe 0.0838 -0.0537
```

This proves: XGBoost tuned scores are in the shared evaluation file next to the Random Forest and baselines on the same rows, and below the Random Forest on all four season/target scores.
