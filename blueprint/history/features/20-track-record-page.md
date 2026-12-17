# Feature: Track-record page

**From build-plan:** feature 20
**Build attempt:** 1
**Branch:** feature/track-record-page
**Status:** verified

## Goal

Add a `/track-record` page that shows planners how the forecast model would have
done in past seasons: its hits, misses and false alarms next to the three
baselines (historical rate, persistence, logistic regression), for Season A and
Season B. All of these results were tested on held-out years. The page is
honest about seasons where the model has no skill. It reads the evaluation
results the backend already serves, and all its text lives in the translation
file.

## In scope

- New route `frontend/src/app/track-record/page.tsx` (server component), with a
  `Track record` link in the header nav.
- Fetch `GET /evaluation?scope=overall` through the existing API client and show,
  for each target (moderate drought first as the headline, then severe) and each
  season (A, then B), a table of four models:
  1. the forecast model, `random_forest` (the model issued by
     `pipeline/dropre_pipeline/forecast.py`, `MODEL = random_forest.MODEL`),
  2. `persistence`, 3. `logistic`, 4. `historical_rate`.
  The columns are droughts caught (`hits`), droughts missed (`misses`), false
  alarms (`false_alarms`), correct "no drought" calls (`correct_negatives`) and
  skill vs the historical rate (`brier_skill_score`, a signed percent such as
  `+2.9%` / `-1.2%`). Above each table: the number of district-seasons tested and
  how many were droughts (`n`, `n_events`).
- Plain-language explanation on the page:
  - What a drought call is: a forecast at the **Alert** tier or higher (at least
    twice the district's historical rate). This matches
    `drought_call_tier: "Alert"` and `Alert: 2.0` in `pipeline/tiers.json`.
  - What a hit, a miss, a false alarm and a correct "no drought" call are.
  - How the test works: the years tested (from `split.folds`, shown as
    `1981-2025`), held out in 5-year blocks (`split.block_years`), with every
    model scored on the same district-seasons.
  - The historical rate never makes a drought call, so it always has 0 hits and
    0 false alarms. This explains the zeros in its row and is not an error.
- No-skill honesty: when the forecast model's `brier_skill_score` for a
  season and target is null or `<= 0`, that table shows a "No skill" badge (the
  existing hatched `noSkill` swatch with its text label). It also gets a note
  saying the forecasts issued for this season show the historical rate instead
  of the model, so in practice they made no drought calls. The model's own
  counts stay in the table, labelled as the model's test result. This is the
  same rule as `tiers.has_skill`.
- States:
  - Loading: a `Suspense` fallback with the `Shell` frame and a loading message
    (`role="status"`, the same as the district page).
  - Service error: an `ApiError` (backend down, or 500 for an unreadable
    evaluation file) shows the `Shell` frame with a friendly message.
  - Empty: no overall results at all shows a "no track record yet" message.
  - Missing row: when a model has no row for a season and target, its cells show
    an em dash, and the row carries visually hidden "no result" text.
- Every-screen rules: the `Notice` ("decision support, not an official
  warning") and the `Footer` (disclaimer; no forecast is passed, so no issue
  date). Page metadata title. The page prints cleanly: tables avoid page
  breaks inside a card, and the nav and links need no special print handling
  beyond what exists.
- Accessible tables: `<table>` with an `aria-labelledby` heading, `scope="col"`
  and `scope="row"` headers, and numbers right-aligned with `tabular-nums`. The
  "No skill" state is shown by its text label, never by colour alone.

## Out of scope

- Any backend or pipeline change: `GET /evaluation` already serves every field
  needed, and evaluation results are not regenerated.
- Per-district and per-decade breakdowns, reliability diagrams and
  precision-recall curves. The API serves them, but the plan line names only
  hits, misses and false alarms against the baselines.
- `random_forest_calibrated` and `xgboost` rows. They were development
  candidates that were never issued (#14, #13). See Open questions.
- Track record of issued forecasts against what actually happened (no forecast
  season has been scored yet; that is the private-trial milestone).
- Kinyarwanda text (#21); charts; a frontend unit test runner.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then review the whole
feature once. `workflow.checkpointCommits` is `disabled`: no checkpoint commits.
`/complete` creates the final feature commit.

## Build steps

- [x] **1. Types, API call and track-record rules.**
  - `frontend/src/types/evaluation.ts`: `EvaluationResult`, `Evaluation` and
    `EvaluationSplit`, mirroring `backend/app/evaluation.py` (the nullable fields
    stay nullable: `district`, `decade`, `brier_skill_score` is typed
    `number | null` to match the pipeline's `_round(None)` even though the
    Pydantic model says `float`; `reliability_bins`, `average_precision`,
    `pr_curve`).
  - `frontend/src/lib/api.ts`: `getEvaluation()` -> `getJson("/evaluation?scope=overall")`.
  - `frontend/src/lib/trackRecord.ts`, pure functions:
    `FORECAST_MODEL = "random_forest"` (commented as mirroring the pipeline),
    `TRACK_MODELS` in display order, `trackTables(results)`, which returns one
    table per target x season with its four model rows (a row is `undefined` when
    the result is missing), its `n` / `n_events` (taken from the first present
    row) and `hasSkill` for the forecast model, and `testedYears(split)` ->
    `{ first, last }` from the folds.
  - Done when: `npm run lint` and `npm run build` pass in `frontend/`, and nothing
    imports the new module yet except type checks.
- [x] **2. The `/track-record` page and nav link.**
  - `frontend/src/app/track-record/page.tsx` with `metadata`, a `Suspense`
    loading fallback, the service-error and empty states, the explanation block
    and the tables.
  - `frontend/src/components/track-record/ResultsTable.tsx` (one season and
    target table, inside the existing `Card` style) and, if the explanation
    grows past a few lines, `HowToRead.tsx`.
  - `frontend/src/app/layout.tsx`: add `<NavLink href="/track-record">`.
  - `frontend/src/messages/en.json`: `nav.trackRecord`, plus `trackRecord.*`
    (title, heading, subtitle, loading, serviceError, empty, explanation lines,
    column headers, `noResult`, the no-skill note) and `models.*` names
    ("Dropre forecast model", "Persistence (last season repeated)",
    "Logistic regression", "Historical rate").
  - Signed-percent formatting is added beside `formatPercent` in
    `frontend/src/lib/i18n.ts` (for example `formatSignedPercent`) only if
    `formatPercent` cannot produce the sign itself.
  - Done when: `npm run lint` and `npm run build` pass. With the backend running
    on the tracked `data/` (`docker compose up --build`, or uvicorn plus
    `npm run dev`), `/track-record` shows four tables. Moderate Season A shows
    the forecast model with 29 hits, 151 misses, 117 false alarms, 1053 correct
    negatives and `+2.9%`. Both Season B tables show the "No skill" badge and
    note. The historical-rate rows show 0 hits and 0 false alarms. The header
    link is marked current on this page. Stopping the backend shows the
    service-error message instead of a crash.

## Files / areas

- New: `frontend/src/types/evaluation.ts`, `frontend/src/lib/trackRecord.ts`,
  `frontend/src/app/track-record/page.tsx`,
  `frontend/src/components/track-record/ResultsTable.tsx` (and optionally
  `HowToRead.tsx`).
- Changed: `frontend/src/lib/api.ts`, `frontend/src/app/layout.tsx`,
  `frontend/src/messages/en.json`, possibly `frontend/src/lib/i18n.ts`.
- Reused unchanged: `components/layout/Shell.tsx`, `Notice.tsx`, `Footer.tsx`,
  `NavLink.tsx`, `components/district/Card.tsx` (or the same classes),
  `components/dashboard/display.ts` `TIER_STYLES.noSkill.swatch`.

## Data / contracts

- Consumed, unchanged: `GET /evaluation?scope=overall` ->
  `{ split: { scheme, block_years, folds: number[][] }, reference_model, results: EvaluationResult[] }`.
  Each result is one `(model_version, season, target)` for `scope: "overall"`.
  Counts are integers. `brier_skill_score` is relative to `historical_rate`
  (`baseline`). Errors: 500 `{"detail": "Evaluation file is unreadable"}`, which
  the client surfaces as `ApiError`.
- Current tracked numbers (`data/evaluation/evaluation_results.json`) for the
  forecast model: A moderate 29/151/117/1053, BSS +0.0287; A severe
  28/68/158/1096, +0.0361; B moderate 6/200/31/1083, -0.0123; B severe
  18/93/128/1081, -0.0028. Season B is therefore no-skill for both targets.
- No new URL parameters. The route `/track-record` matches the overview's
  proposed screen path.

## Testing

- Frontend has no unit test runner (`AGENTS.md`), so the `trackRecord.ts` logic
  is verified by `npm run lint`, `npm run build` and the page itself against the
  numbers above. No browser test command exists.
- Backend is unchanged. Run `python -m pytest` in `backend/` once as a
  regression check, since the page depends on `/evaluation`.
- UI evidence (`verification.uiEvidence: when-available`): a screenshot of
  `/track-record` if a browser tool is available, otherwise record the manual
  run.

## Notes for the AI

- Next.js 16: read `frontend/AGENTS.md` and the bundled docs before using
  framework APIs. Follow the district page's pattern for `Suspense`, `ApiError`
  handling and `Shell`.
- The issued forecast model is the raw `random_forest`, not
  `random_forest_calibrated`. Calibration scored lower in #14, and
  `forecast.py` issues `random_forest`.
- Keep the drought-call explanation as fixed translated text. The backend does
  not serve `pipeline/tiers.json`, and adding an endpoint for it is not needed
  now. Note in a code comment near the message use that it mirrors
  `drought_call_tier`.
- Do not compute extra metrics (hit rate, false-alarm ratio) unless they are
  only a plain restatement of the counts. "Caught 29 of 180" is fine.
- Evaluation strings come from our own pipeline file. Render them as text
  (React escaping), never as HTML.

## Open questions

These were decided by default for review; confirm or change them at spec review:

1. **No-skill seasons:** show the model's own tested counts with a "No skill"
   badge and a note that issued forecasts use the historical rate (so they made
   no drought calls). The alternative is to replace the model's row with the
   historical-rate counts in those seasons.
2. **Models shown:** only the issued forecast model plus the three baselines.
   The alternative is to also list the calibrated Random Forest and XGBoost as
   "tested, not used".


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10866,"specSha256":"e6dd04796743e6b0d3aa22cc161675dee283c204a9f3de20912d053683067686","branch":"refs/heads/feature/track-record-page","head":"ed6fee8ef2abb4628c4b18dabd8068f711ce444a","baseRef":"refs/heads/main","baseCommit":"ed6fee8ef2abb4628c4b18dabd8068f711ce444a","sourceTree":"dbd2ecf5d92ec771d90a9148b969df757cebcf6c","landing":"local-merge","absentOptional":[]} -->

## Try it now

1. From the project root run `docker compose up --build` (or `uvicorn app.main:app --reload --port 8000` in `backend/` and `npm run dev` in `frontend/`).
2. Open http://localhost:3000/track-record, or click **Track record** in the header; the link is underlined as the current page.
3. Under **Moderate drought (SPI ≤ -1)**, **Season A · Sep-Dec** shows **Dropre forecast model** with 29 · 151 · 117 · 1,053 · +2.9%. **Season B · Mar-May** shows the hatched **No skill** badge and the note that issued forecasts use the historical rate.
4. Every **Historical rate** row shows 0 hits and 0 false alarms.
5. Stop the backend and reload: the page shows "The forecast service is not responding…" instead of crashing.
