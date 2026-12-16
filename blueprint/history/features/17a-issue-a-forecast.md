# Feature: Issue a forecast

**From build-plan:** feature 17a
**Build attempt:** 1
**Branch:** feature/issue-a-forecast
**Status:** verified

## Goal

Add a command, `python -m dropre_pipeline.forecast --season B --year 2027`.
It trains the final model on every labelled year and forecasts drought for
all 30 districts for one season. It then writes the forecast to
`data/forecasts/` as one new file. A forecast that has already been issued is
never overwritten.

This is the step the scheduled job (17c) will later run after the data refresh
(17b). Today a person runs it by hand.

## In scope

- New module `pipeline/dropre_pipeline/forecast.py` with a CLI.
- **Model:** the raw tuned Random Forest (`random_forest.fit_random_forest`).
  Feature 14's archive and the README name the raw forest, not the calibrated
  one, as the model to issue. It is fitted per target (moderate and severe) on
  the requested season's rows for every labelled year.
- **Features:** `features.build_features(climate, indices,
  reference_years=all climate years)`, the same call `features.main` makes.
  The forecast rows are pivoted to one column per feature. They are not
  passed through `baselines.model_table`, because that keeps only rows that
  have a label.
- **Range:** `prob_low` and `prob_high` are the 10th and 90th percentiles of
  the fitted forest's per-tree probabilities (`best_estimator_.estimators_`).
  This is the user's choice. Document it as model spread, not a confidence
  interval.
- **Skill rule:** `tiers.has_skill(results, "random_forest", season, target)`
  on `data/evaluation/evaluation_results.json`.
- **Tier**, decided by the user: the tier follows the value the app shows.
  - When `has_skill` is true, the tier comes from `probability`.
  - When it is false, the tier comes from `historical_rate`, which always
    gives `Normal`. The model's own `probability` is still archived.

  Reference rates and multipliers come from `tiers.reference_rates`,
  `tiers.assign_tiers` and `pipeline/tiers.json`, as in evaluation.
- **Historical rate:** each district's share of labelled years with the
  target true, for that season and target. This is
  `baselines.historical_rate` over all labelled years. The season-wide
  fallback is the mean of the district rates, the same rule `evaluation.score`
  uses.
- **Archive file:** written once, by exclusive create. If the file already
  exists, the command fails and changes nothing.
- Tests and a README section.

## Out of scope

- Downloading or refreshing data (17b) and scheduling, committing or
  publishing (17c). The command never runs `git commit`. A person commits the
  file, which is the human approval step for now.
- In-season 10-day updates (feature 23).
- Serving or showing forecasts (features 26, 18 and 19).
- Changing the model, its tuning, the tier settings or the skill results.
- Re-issuing, amending or deleting an issued forecast.

## Build loop

`workflow.stepReview` is `feature`. Build all the steps in order, then stop
once for review of the whole feature. `workflow.checkpointCommits` is
`disabled`, so do not make checkpoint commits. `/complete` makes the single
feature commit.

## Build steps

- [x] **1. Forecast table.** In `forecast.py`, add `forecast_rows(climate,
  indices, labels, results, settings, season, year)`. It returns one row per
  district and target, 60 in total, with the columns listed under Data /
  contracts. It does not set `model_version`, `data_as_of` or `created_at`;
  step 2 adds those.

  It raises `ValueError` with a message the CLI prints when:
  - the season is not A or B;
  - feature rows are missing for any of the 30 districts. The message says
    which climate month the season needs and the last month in the climate
    table;
  - a label already exists for that district, season and year. That would be
    a hindcast, not a forecast;
  - `has_skill` finds no result;
  - the training labels have a single class (this error comes from
    `fit_random_forest`).

  *Done when* the `tests/test_forecast.py` cases pass. They use small
  synthetic tables and shrink the forest with a monkeypatch, like
  `tests/test_random_forest.py` does, and cover:
  - 60 rows with the contract columns;
  - `0 <= prob_low <= prob_high <= 1`;
  - with skill, the tier comes from `probability`;
  - without skill, the tier is `Normal` while `probability` is kept;
  - a zero district rate uses the season-wide fallback;
  - each of the errors above;
  - two runs give identical rows.

- [x] **2. Archive and CLI.** Add `write_forecast(table, out_dir)`.
  - It names the file `forecast_<year><season>_<issue_date>.csv`, for example
    `forecast_2027B_2027-02-28.csv`.
  - It writes by exclusive create (`open(path, "x")` or an equivalent that
    can never replace a file), so an existing file raises `FileExistsError`
    and is left byte-for-byte unchanged.
  - It creates `out_dir` if needed.

  `main()` parses `--season`, `--year` and `--out-dir` (default
  `paths.FORECASTS_DIR`). It reads the climate, index, label, evaluation and
  tier files and fills in:
  - `model_version`: `random_forest@<git short SHA>`, plus `-dirty` when
    `git status --porcelain` shows changes under `pipeline/` or
    `data/processed/`. If git is unavailable, it is `random_forest@unknown`.
  - `data_as_of`: the last day of the latest climate month the features used.
  - `created_at`: the current UTC time, ISO 8601, to the second.

  These are passed in as arguments so tests can fix them. On success it
  prints the path and a tier count per target, and exits 0. On any of the
  known errors it prints `forecast: failed: <message>` and exits 1.
  *Done when* tests cover the file name and contents, the refusal to
  overwrite (the existing bytes are unchanged), and the CLI's exit codes for
  success and for an existing file. Also run it once on the real data:
  `python -m dropre_pipeline.forecast --season B --year 2026 --out-dir
  <scratch>`. That is the only season the current data (climate to December
  2025) can issue. It should write 60 rows with every Season B tier `Normal`,
  because Season B has no skill. A second identical run must fail with exit 1.
  Do not commit that file: its issue date, 28 Feb 2026, has already passed.

- [x] **3. Document.** Add an "Issue a forecast" section to
  `pipeline/README.md` covering:
  - the command and its options;
  - the inputs and the output columns;
  - the model, range, skill and tier rules above;
  - that a forecast is written once and never rewritten;
  - that issuing needs climate data up to the month before the issue month
    (July for Season A, December for Season B);
  - that committing the file is a manual step until 17c.

  Replace the Random Forest section's line "the forecast job (#17) trains the
  final model" with a link to this section.
  *Done when* the section is there and its command matches the CLI.

## Files / areas

- `pipeline/dropre_pipeline/forecast.py` (new)
- `pipeline/tests/test_forecast.py` (new)
- `pipeline/README.md`
- Reused without changes: `features.py` (`build_features`, `FEATURE_NAMES`,
  `issue_date`, `latest_known_month`, `month_end`), `random_forest.py`
  (`fit_random_forest`, `RF_FEATURES`), `baselines.py` (`TARGETS`,
  `historical_rate`, `read_labels`), `tiers.py`, `evaluation.py`
  (`labelled_years`, `RESULTS_OUT`), `drought_labels.py` (`LABELS_OUT`,
  `CLIMATE_OUT`, if that is where they live; check the imports that
  `features.main` and `evaluation.main` use), and `paths.FORECASTS_DIR`.

## Data / contracts

The archive file `data/forecasts/forecast_<year><season>_<issue_date>.csv` is
tracked in git and append-only: it is never rewritten. It is UTF-8 CSV with a
header and one row per district and target (60 rows), sorted by `target` and
then `district`.

| column | type | meaning |
|---|---|---|
| `district` | str | one of the 30 district names |
| `season` | `A` / `B` | |
| `year` | int | year of the rains |
| `issue_date` | date `YYYY-MM-DD` | `features.issue_date(season, year)` |
| `target` | `moderate` / `severe` | `drought_moderate_or_worse` / `drought_severe_or_worse` |
| `probability` | float 0–1, 4 dp | forest probability |
| `prob_low`, `prob_high` | float 0–1, 4 dp | 10th and 90th percentiles of per-tree probabilities |
| `historical_rate` | float 0–1, 4 dp | district rate over all labelled years |
| `has_skill` | `True` / `False` | overall Brier skill score of `random_forest` > 0 for this season and target |
| `tier` | Normal / Watch / Alert / Warning | from `probability` if `has_skill`, else from `historical_rate` |
| `model_version` | str | `random_forest@<sha>[-dirty]` |
| `data_as_of` | date `YYYY-MM-DD` | last day of the latest climate month used |
| `created_at` | `YYYY-MM-DDTHH:MM:SSZ` | UTC time the file was written |

This adds `target` to the overview's Forecast model. Both targets are issued
because both are evaluated. The map tier is the row whose `target` equals
`tier_target` in `tiers.json`, which is `moderate` today. Feature 26 reads this
format, so changing it later means changing the backend too.

## Testing

- `cd pipeline && python -m pytest`. The new tests must not need network
  access, git or the real data files.
- The real-data run in step 2 is a manual check written to a scratch folder.
  Record its output in the handoff.

## Notes for the AI

- `fit_random_forest` uses `n_jobs=-1` and takes a few minutes per target on
  real data. The tests must monkeypatch the grid and forest size, as
  `test_random_forest.py` does.
- Per-tree probabilities: each tree's `predict_proba(X)[:, 1]`. A tree trained
  on only one class can return a single column, so guard for that through
  `tree.classes_`.
- Do not use `drought_labels._write_csv` for the archive: it replaces files.
- Keep `forecast.py` out of `evaluation.py` and every other model module.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9851,"specSha256":"c2ad24ddb4a51add0cf274cd84cc1af87da8abfc21d30383ed079bec9514d49b","branch":"refs/heads/feature/issue-a-forecast","head":"24fcad8c580175a66f1009d175ffddae1034d1b7","baseRef":"refs/heads/main","baseCommit":"24fcad8c580175a66f1009d175ffddae1034d1b7","sourceTree":"55bb479a2b4dcee200f195bac06ab084ce0726d3","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```sh
cd pipeline
python -m dropre_pipeline.forecast --season B --year 2026 --out-dir ../scratch-forecast
python -m dropre_pipeline.forecast --season B --year 2026 --out-dir ../scratch-forecast
```

Expected:

The first run prints `Wrote 60 rows to ...forecast_2026B_2026-02-28.csv`, then `moderate Normal 30, Watch 0, Alert 0, Warning 0  (no skill: tier from historical rate)` and the same line for `severe`, and exits 0. The second run prints `forecast: failed: [Errno 17] File exists: ...` and exits 1. Delete `../scratch-forecast` afterwards.

This proves:

The command issues a 60-row Season B forecast whose tiers all come from the historical rate, and refuses to overwrite an issued forecast.
