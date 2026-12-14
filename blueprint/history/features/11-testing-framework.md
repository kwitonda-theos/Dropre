# Feature: Testing framework

**From build-plan:** feature 11
**Build attempt:** 1
**Branch:** feature/testing-framework
**Status:** verified

## Goal

One shared way to judge every model: year-blocked cross-validation (5-year
blocks, all 30 districts of a year held out together, features rebuilt from
training years only), scored by Brier skill score against the historical rate,
reliability bins and precision-recall. The results go to a tracked JSON file in
the overview's EvaluationResult shape, so the Random Forest and XGBoost (#12,
#13) plug into the same runner, and the API and track-record page (#26, #20) can
serve the file later. This feature scores the three baselines from #10.

## In scope

- **Splits:** the labelled years (1981-2025) cut into consecutive 5-year blocks
  from the first labelled year: 1981-85, ..., 2021-25, 9 folds. A shorter last
  block is allowed if the year range changes. Each fold holds out one block and
  trains on all other labelled years.
- **Runner:** `cross_validate(climate, indices, labels, predict, folds)`. For
  each fold it calls `build_features(..., reference_years=train_years)`, builds
  the model table and calls `predict(table, train_years, test_years)`.
  - The predictor returns the long predictions table.
  - Any tuning is the predictor's job and must use only the rows it is given as
    training (#12).
  - The runner replaces #10's `leave_one_year_out`, which is removed.
- **Predictions column rename:** in the baselines' predictions, `baseline`
  becomes `model`, so later models share the shape.
- **Scores per model, season and target**, at three scopes: overall, per
  district and per decade (1980s = 1981-89, ..., 2020s = 2020-25).
  - `brier`: the mean of (probability − observed)².
  - `brier_skill_score`: 1 − brier / brier of the historical-rate predictions on
    the same rows. Null when the reference Brier is 0. It is 0 by definition for
    `historical_rate` itself.
  - `n` and `n_events`.
- **Reliability bins** (overall scope only): 10 equal-width probability bins
  [0, 0.1), ..., [0.9, 1.0]. Each bin records `count`, `mean_forecast` and
  `observed_frequency`. Empty bins are omitted.
- **Precision-recall** (overall scope only):
  - `average_precision` (scikit-learn `average_precision_score`).
  - `base_rate`, which is the no-skill line.
  - `pr_curve`: interpolated precision at recall 0.00, 0.05, ..., 1.00, where
    precision at r is the maximum precision with recall ≥ r.
- `hits`, `misses`, `false_alarms` and `correct_negatives` are written as null.
  #14 fills them once tier thresholds exist.
- **Command:** `python -m dropre_pipeline.evaluation` scores the three baselines
  and writes:
  - `data/evaluation/evaluation_results.json`, tracked
  - `data/features/predictions_blocked.csv`, gitignored, replacing
    `baseline_predictions_loyo.csv`

  It prints the overall table and the run time.
- `paths.py` gains `EVALUATION_DIR`. Update the README: the Baselines section
  loses its command, and an Evaluation section is added.

## Out of scope

- Hit, miss and false-alarm counts, tiers and calibration (#14).
- A bootstrap range on BSS (not chosen).
- Random Forest, XGBoost and nested tuning (#12, #13).
- Refitting labels per fold. The labels stay fixed truth, and the limitation
  stays documented (see Notes).
- Drawing charts. Reliability and PR are stored as data; the dashboard draws
  them (#20). No plotting dependency.
- Serving the file from the backend (#26), and any frontend work.
- A faster DMI source.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit.

## Build steps

- [x] **1. Splits and runner.** Create `pipeline/dropre_pipeline/evaluation.py`
  with `year_blocks(years, size=5)` and `cross_validate(...)`, generalised from
  `baselines.leave_one_year_out`.
  - In `baselines.py`: rename the `baseline` output column to `model`, and remove
    `leave_one_year_out`, `brier_summary`, `main` and `PREDICTIONS_OUT`. The
    predictors stay.
  - Move the runner test from `test_baselines.py` to
    `pipeline/tests/test_evaluation.py`, and adapt it to blocks.

  Done when: tests show:
  - `year_blocks(range(1981, 2026))` gives 9 blocks of 5 consecutive years, and
    a 7-year range gives blocks of 5 and 2
  - every fold's `build_features` call gets exactly the years outside its block
  - each labelled row is predicted exactly once per target and model
  - a held-out block's predictions equal a direct fit on features built without
    that block

  `python -m pytest` passes.
- [x] **2. Scores.** Add pure functions over the predictions table: Brier and
  BSS at the three scopes, reliability bins and the PR summary.

  Done when: tests with small hand-computed tables show:
  - Brier and BSS values, BSS = 0 for `historical_rate`, and null BSS when the
    reference Brier is 0
  - district and decade grouping, including the 1981-89 decade
  - bin edges: 0.1 goes in the second bin, and 1.0 goes in the last bin
  - empty bins are omitted
  - `pr_curve` has 21 points with non-increasing precision, and
    `average_precision` matches scikit-learn
  - a perfect forecast gives BSS 1 and average precision 1

  `python -m pytest` passes.
- [x] **3. Command, output and docs.** Add `EVALUATION_DIR` to `paths.py` and
  `main()` to `evaluation.py`.
  - It reads `CLIMATE_OUT`, `CLIMATE_INDICES_FILE` and `LABELS_OUT`, runs the
    baselines through `cross_validate` with the 5-year blocks, and writes both
    files atomically.
  - It prints, per season and target, each model's Brier, BSS and average
    precision, plus the run time.
  - On `OSError`/`ValueError`/`KeyError` it exits 1 with a one-line message.
  - Delete the stale `data/features/baseline_predictions_loyo.csv` (gitignored)
    if present.

  Update the README.

  Done when:
  - `python -m dropre_pipeline.evaluation` writes both files, and a second run
    leaves `git diff data/evaluation` empty (deterministic output).
  - The JSON holds 3 models × 2 seasons × 2 targets × (1 overall + 30 districts
    + 5 decades) = 432 results.
  - The printed table and run time are pasted in the review handoff.
  - `python -m pytest` passes.

## Files / areas

- `pipeline/dropre_pipeline/evaluation.py`: new
- `pipeline/dropre_pipeline/baselines.py`: column rename; LOYO runner and
  command removed
- `pipeline/dropre_pipeline/paths.py`: `EVALUATION_DIR`
- `pipeline/tests/test_evaluation.py`: new
- `pipeline/tests/test_baselines.py`: runner and Brier tests moved out; the
  column rename applied
- `pipeline/README.md`: Baselines section trimmed; Evaluation section added
- Outputs:
  - `data/evaluation/evaluation_results.json`: new, tracked
  - `data/features/predictions_blocked.csv`: gitignored

## Data / contracts

**`data/features/predictions_blocked.csv`** has the columns `district, season,
year, target, model, probability, observed`, sorted by `season, target, model,
district, year`, with floats to 4 decimals. It is a working file, with no
consumer contract.

**`data/evaluation/evaluation_results.json`** is a tracked file that later
features read, so this shape is a contract. It is UTF-8, 2-space indented,
floats rounded to 4 decimals, with no timestamps, so reruns are byte-identical.
Keys are sorted as listed.

```json
{
  "split": {"scheme": "year_blocks", "block_years": 5,
            "folds": [[1981, 1982, 1983, 1984, 1985], "..."]},
  "reference_model": "historical_rate",
  "results": [
    {
      "model_version": "persistence",
      "season": "A",
      "target": "moderate",
      "scope": "overall",
      "district": null,
      "decade": null,
      "test_years": [1981, "...", 2025],
      "n": 1350,
      "n_events": 180,
      "brier": 0.1145,
      "brier_skill_score": 0.0386,
      "baseline": "historical_rate",
      "reliability_bins": [{"bin_low": 0.0, "bin_high": 0.1, "count": 412,
                            "mean_forecast": 0.07, "observed_frequency": 0.06}],
      "average_precision": 0.21,
      "base_rate": 0.1333,
      "pr_curve": [{"recall": 0.0, "precision": 0.5}],
      "hits": null, "misses": null, "false_alarms": null, "correct_negatives": null
    }
  ]
}
```

The numbers above are illustrative only.

- **`scope`** is `overall`, `district` or `decade`.
- **`district`** is set only for district rows. It is the district name, the
  repo's existing key in place of the overview's `district_id`.
- **`decade`** is set only for decade rows, as the int start year, e.g. 1980.
- **`reliability_bins`**, **`average_precision`** and **`pr_curve`** are null for
  district and decade rows.
- **`model_version`** is the model name for now (`historical_rate`,
  `persistence`, `logistic`). #12-#14 may use real version strings.
- **`target`**, **`scope`**, **`decade`**, **`n`**, **`n_events`**,
  **`base_rate`**, **`average_precision`** and **`pr_curve`** are additions to
  the overview's EvaluationResult. Report them at review so `/overview` can
  record them.
- **Order:** `results` is sorted by `model_version, season, target, scope`, then
  district or decade.
- **Lifecycle:** each run rewrites the file whole. Unlike forecasts, evaluation
  results are not append-only.

## Testing

- `python -m pytest` from `pipeline/`. The baseline at spec time is 110 passed.
  Moved tests keep their count, apart from the deleted LOYO-specific assertions.
- New tests use small synthetic tables, with no real data files.
- The real-data run in step 3 is evidence, not a test. Report its output as
  observed.

## Notes for the AI

- Reuse `baselines.model_table`, `predict_baselines`, `TARGETS` and `KEYS`.
  Reuse `features.build_features` and `drought_labels._write_csv` for the CSV.
  Write the JSON atomically the same way (temp file, then `os.replace`).
- Use `sklearn.metrics.average_precision_score` and `precision_recall_curve`.
  Add no new dependency.
- BSS must compare against the historical-rate rows for the same keys and
  target. Join on `district, season, year, target`; never on position.
- A scope with only one class (for example a district with no events in a
  decade) still gets Brier and BSS. Precision-recall exists only at the overall
  scope, so it never sees a single class there, unless the labels change.
- **Label limitation:** labels use SPI fitted on all years. Keep them as fixed
  truth and say so in the README. Refitting labels per fold would change the
  truth between folds and make scores incomparable across models.
- Expect the run to take about a fifth of #10's 124 s (9 `build_features` calls
  instead of 45).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10915,"specSha256":"234c688f370ec5de18cc5b1982e4dafca648b8c40fa4b8adfc91ad9cf5f5352f","branch":"refs/heads/feature/testing-framework","head":"63ef428f5bfda9717f53c2c27dcb000f323f62b4","baseRef":"refs/heads/main","baseCommit":"63ef428f5bfda9717f53c2c27dcb000f323f62b4","sourceTree":"168eaa958905343b4e4a9ff84a8f4734a854f51e","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```
cd pipeline
python -m dropre_pipeline.evaluation
```

Expected (after about 25 seconds):

```
Wrote 16020 predictions to ...\data\features\predictions_blocked.csv
Wrote 432 results to ...\data\evaluation\evaluation_results.json
Folds: 1981-1985, 1986-1990, 1991-1995, 1996-2000, 2001-2005, 2006-2010, 2011-2015, 2016-2020, 2021-2025
...
  Season A  moderate  persistence      Brier 0.1143  BSS +0.048  AP 0.212  (n=1350)
...
```

Running it again leaves `git diff data/evaluation` empty.

This proves: the baselines are scored by 5-year-block cross-validation with Brier skill score, reliability bins and precision-recall, written to a deterministic tracked JSON file.
