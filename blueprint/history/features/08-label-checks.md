# Feature: Label checks

**From build-plan:** feature 8
**Build attempt:** 1
**Branch:** feature/label-checks
**Status:** verified

## Goal

Find out whether the drought labels from feature 7 agree with what happened.
Compare them with reported drought events and with district crop-yield
shortfalls from NISR's Seasonal Agricultural Survey. Set `check_status` on the
labels that have a report, and write down where the labels agree and where they
do not, before any model is trained on them.

## In scope

- A hand-collected, sourced table of reported drought events,
  `data/events/reported_drought_events.csv`.
- `check_status` set to `matches_report` or `conflicts` for district-seasons
  that have a district-level report. All others stay `unchecked`.
- A yield comparison for maize and bush beans against each district's own
  median, written to `data/processed/label_check_yields.csv`.
- `python -m dropre_pipeline.label_checks` runs both checks and prints a summary.
- `python -m dropre_pipeline.drought_labels` applies the same events, so a rerun
  does not reset checked labels to `unchecked`.
- A written findings note, `pipeline/LABEL_CHECKS.md`, a README section and
  pytest tests.

## Out of scope

- Changing the SPI thresholds, season windows or any SPI/SPEI value. This feature
  reports disagreement; changing the label definition is a separate decision.
- Survey microdata, and the rest of `SurveyDistrictAggregate` (irrigation, input
  use, segment counts).
- Adding the 2026 Season B workbook (`data/Tables_2026 Season B.xlsx`) to the
  yields. The labels stop at 2025.
- Showing check results in the API or dashboard.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review of
the whole feature. `workflow.checkpointCommits` is `disabled`: no checkpoint
commits between steps. `/complete` makes the one feature commit.

## Build steps

1. [x] **Collect reported events.** Search public sources (government, UN and
   humanitarian reports, established news outlets) for Rwandan drought in the
   rains of 1981 to 2025, starting with the events the overview names (2016 crop
   losses, 2021 eastern relief, 2025 Kayonza aid). Write
   `data/events/reported_drought_events.csv` to the contract below. Add a row only
   from a page that was actually opened during this step. Record the season and
   year of the rains that failed, not the date of the article or the aid. If the
   source does not make the season clear, leave the event out of the CSV and list
   it for the findings note. Add `EVENTS_FILE` to `paths.py`.
   **Done when:** every row has a working URL and a description that supports its
   district, season and year, the left-out events are listed, and the
   `test_paths.py` tests pass.

2. [x] **Apply reports to labels.** New module
   `dropre_pipeline/reported_events.py`:
   - `load_events(path)` reads the CSV and raises `ValueError` naming the row for
     an unknown district or province, a season other than `A` or `B`, a missing
     year, source or URL, or a row with both or neither of district and province;
   - `apply_check_status(labels, events)` returns the labels with `check_status`
     set by the rule in Data / contracts.

   `drought_labels.main()` applies it before writing. A missing events file leaves
   every row `unchecked` and prints a notice. An invalid one exits non-zero and
   writes nothing, like other input errors.
   **Done when:** tests cover match, conflict, no report, a province-only row, two
   reports for one district-season, each invalid row, and a `drought_labels`
   `main()` run that keeps the statuses (with the events path pointed at
   `tmp_path`).

3. [x] **Yield comparison.** New module `dropre_pipeline/label_checks.py` with
   `yield_anomalies(yields)`: for `maize` and `bush_beans`, per district, season
   and crop, `anomaly = yield / median - 1`, with the median over every survey
   year that has a value for that district, season and crop. Empty yields are
   dropped, and a group with fewer than 5 values is left out and counted. Then
   `compare(anomalies, labels)` joins on district, season and year.
   The summary gives, per crop and season: the number of district-seasons
   compared, the median anomaly and the share with a shortfall
   (`anomaly <= -0.15`) for drought and non-drought labels, the Spearman
   correlation of SPI and of SPEI with the anomaly, and the number of drought
   districts in each year.
   **Done when:** tests with hand-worked values cover the anomaly, the exact -0.15
   boundary, the short-group exclusion, empty yields, and a season with no drought
   labels (shown as no value, not an error).

4. [x] **Command and real run.** `main()` loads the labels, yields and events,
   rewrites `drought_labels_season.csv` with the new `check_status`, writes
   `label_check_yields.csv`, and prints the report counts and the yield summary.
   Both files are written to a temp file and moved into place. A missing input or
   a `ValueError` exits non-zero with a one-line message and writes nothing.
   Run it on the real data.
   **Done when:** a `tmp_path` test of `main()` passes; on the real data only
   `check_status` differs in the labels file (2,700 rows, other columns
   unchanged), and the full pipeline test suite passes.

5. [x] **Findings and docs.** Write `pipeline/LABEL_CHECKS.md` from the real run:
   the match and conflict counts, each conflict with its source and SPI, the
   province-only reports with how many of that province's districts were flagged,
   the left-out events, the yield results, the limits (listed in Notes) and a plain
   verdict on whether the labels are fit to train on. Add a "Label checks" section
   to `pipeline/README.md` with the command, inputs, outputs and rules.
   **Done when:** every number in the note appears in, or follows directly from,
   the command output or the committed CSVs.

## Files / areas

- `data/events/reported_drought_events.csv` (new, tracked)
- `pipeline/dropre_pipeline/reported_events.py`, `label_checks.py` (new)
- `pipeline/dropre_pipeline/drought_labels.py`, `paths.py`
- `pipeline/tests/test_reported_events.py`, `test_label_checks.py` (new),
  `test_drought_labels.py`, `test_paths.py`
- `pipeline/LABEL_CHECKS.md` (new), `pipeline/README.md`
- `data/processed/drought_labels_season.csv`, `label_check_yields.csv` (new)
- Read only: `data/processed/sas_district_yields.csv`

## Data / contracts

**`reported_drought_events.csv`**:
`district, province, season, year, source, description, url`

- Exactly one of `district` or `province` is filled. A source that names several
  districts gets one row per district. A source that only names a province gets
  one province row.
- Names match the other data files. Provinces are `Eastern`, `Northern`,
  `Southern`, `Western` and `Kigali City`, with the 30-district mapping held in
  `reported_events.py`.
- `season` is `A` or `B`; `year` is the calendar year of the rains, as in the
  labels. `description` is a short statement in our own words of what the source
  reports.
- Rows report drought or drought damage only.

**`check_status`**, per district-season:

| Case | Value |
|---|---|
| District report, `drought_moderate_or_worse` is True | `matches_report` |
| District report, flag is False | `conflicts` |
| No district report, or the flag is empty | `unchecked` |

Province-only rows never set `check_status`, because "dry in the east" does not
say which districts. Absence of a report never counts as absence of drought.

**`label_check_yields.csv`**:
`district, season, year, crop, yield_kg_ha, median_yield_kg_ha, anomaly, spi, spei, drought_moderate_or_worse, drought_severe_or_worse`.
Floats to 4 decimals, rewritten whole on each run.

## Testing

Pytest on small synthetic frames and `tmp_path` files, as listed in the steps. No
test reads the real data or the network. The event collection is checked by
reading the sources, and the real run is reported with its numbers.

## Notes for the AI

- Type hints on every signature. Reuse `_write_csv` from `drought_labels.py`.
  `reported_events.py` must not import `drought_labels`, to avoid a cycle.
- Limits to state in the findings: about 9 survey years per district; few distinct
  drought seasons fall inside them, and neighbouring districts share weather, so
  district-seasons are not independent (no significance claims); yields also move
  with seed, inputs, pests, floods and survey method; the median includes drought
  years and no trend is removed; reports are patchy and favour severe, recent and
  eastern events; an in-season dry spell can damage crops without a low seasonal SPI.
- If the sources or yields point to a problem with the labels, say so plainly in
  the findings and raise it with the user. Do not adjust anything to improve
  agreement.
- Add no new dependency. pandas and scipy are already pinned.

## Open questions

These have a proposed answer above. Change any of them before implementing.

1. **Crops:** maize and bush beans. Maize is published in every survey season;
   bush beans is missing 2018 A and 2019 B, neither of which has a drought label.
2. **Shortfall:** 15% or more below the district's median.
3. **Province-only reports:** summarised, but they do not set `check_status`.
4. **Own reports:** if you hold MINEMA, MINAGRI or relief records, share them
   before step 1.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9378,"specSha256":"7fd52aa5b55f7fa007ef1fb34ebde1afd2c009cf51e4c998fba3a14b4e9568eb","branch":"refs/heads/feature/label-checks","head":"9555086912d7aab5f10eef7fc11af85f511085ed","baseRef":"refs/heads/main","baseCommit":"9555086912d7aab5f10eef7fc11af85f511085ed","sourceTree":"90da63fa7591ec891530bbaefc03ee87de247051","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```sh
cd pipeline
python -m dropre_pipeline.label_checks
```

Expected:

```
check_status: unchecked 2685, conflicts 12, matches_report 3
...
Province report Eastern A 2021: 0 of 7 districts labelled drought
```

This proves: the reports are applied to the labels, giving the counts above.
