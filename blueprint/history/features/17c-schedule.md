# Feature: Schedule

**From build-plan:** feature 17c
**Build attempt:** 1
**Branch:** feature/schedule
**Status:** verified

## Goal

A GitHub Actions workflow that, at the end of August (Season A) and the end of
February (Season B), refreshes the climate data (#17b), issues that season's
forecast (#17a), and commits both to the repository, so every issued forecast is
archived in git without a person running the pipeline. It replaces the manual
"review and commit" step both 17a and 17b documented as temporary until this
feature.

## In scope

- `pipeline/dropre_pipeline/schedule.py`: a small command that says which
  season and year to issue for a given UTC date, or nothing when the date is not
  an issue date. It reuses `features.issue_date(season, year)` (31 August for A,
  last day of February for B, year of the rains), so leap years come out right.
- `.github/workflows/forecast.yml`: the scheduled job, plus a manual
  `workflow_dispatch` with optional season and year inputs as the fallback for a
  missed or failed run.
- Tests for `schedule.py`; a parse check for the workflow file.
- `pipeline/README.md`: a "Scheduled job" section and the two "manual until
  #17c" passages rewritten.

## Out of scope

- The 10-day in-season updates the overview's Schedule line also names. They are
  not part of the 17c build-plan line.
- Rerunning evaluation (`evaluation_results.json`) or `features`/`label_checks`/
  `vulnerability` in the job. `refresh` already reruns climate indices and drought
  labels; nothing else changes.
- Retry loops, notifications beyond GitHub's own failed-run email, a dry-run
  mode, or `EE_SERVICE_ACCOUNT_JSON` (no code uses it yet).
- Any change to `forecast.py` or `refresh.py` behaviour.
- Branch protection or repository settings on GitHub (the user's to manage).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review
of the whole feature. `workflow.checkpointCommits` is `disabled`: no checkpoint
commits between steps. `/complete` creates the single feature commit.

## Build steps

- [x] **1. Issue-date command.** Add `pipeline/dropre_pipeline/schedule.py`:
  - `season_due(day: date) -> tuple[str, int] | None`: returns `("A", day.year)`
    when `day == features.issue_date("A", day.year)`, `("B", day.year)` when it
    equals `features.issue_date("B", day.year)`, else `None`. Compare as plain
    dates (`issue_date` returns a `pd.Timestamp`).
  - `main(argv=None) -> int`: `python -m dropre_pipeline.schedule [--date YYYY-MM-DD]`,
    default today in UTC (`datetime.now(timezone.utc).date()`, behind a
    `utc_today()` seam for tests). When due, print exactly two lines,
    `season=<A|B>` and `year=<YYYY>`, to stdout (the workflow appends them to
    `$GITHUB_OUTPUT`); when not due, print nothing to stdout and a one-line note
    to stderr. Exit 0 in both cases; exit 2 (argparse) on a malformed `--date`.
  - Module docstring in the style of `forecast.py`.
  - Tests in `pipeline/tests/test_schedule.py`: 31 Aug 2027 -> A 2027;
    28 Feb 2027 -> B 2027; 28 Feb 2028 -> None (leap year); 29 Feb 2028 ->
    B 2028; 30 Aug and 1 Mar -> None; `main(["--date", "2027-08-31"])` prints the
    two lines; a non-issue date prints nothing to stdout; a bad date exits 2.

  **Done when** `python -m pytest tests/test_schedule.py` passes and
  `python -m dropre_pipeline.schedule --date 2028-02-29` prints `season=B` and
  `year=2028`.

- [x] **2. Workflow.** Add `.github/workflows/forecast.yml` (the folder holds no
  workflows yet; `.github/modernize/` is unrelated local tooling, leave it):
  - **Triggers:** `schedule` with `cron: "0 6 31 8 *"` (31 August) and
    `cron: "0 6 28,29 2 *"` (28 and 29 February; `schedule.py` drops the 28th in
    a leap year). 06:00 UTC is 08:00 in Kigali, same calendar day.
    `workflow_dispatch` with inputs `season` (type `choice`, options `auto`/`A`/`B`,
    default `auto`, which means "use today's date"; an empty choice option is
    not reliably accepted by GitHub) and `year` (string, default empty; must be
    four digits when given).
  - **One job**, `ubuntu-latest`, `timeout-minutes: 60`, guarded by
    `if: github.ref == 'refs/heads/main'` so a forecast is never archived on
    another branch. `permissions: contents: write`. `concurrency:` a fixed group
    (`forecast`) with `cancel-in-progress: false`, so two runs never interleave.
  - **Steps, in order:**
    1. `actions/checkout` and `actions/setup-python` (Python `3.12`, pip cache
       keyed on `pipeline/requirements.txt`). Use the current major release tags
       of both actions at implementation time.
    2. `pip install -r requirements.txt` in `pipeline/` (moved before Decide:
       `schedule.py` imports pandas through `features`).
    3. **Decide:** with both dispatch inputs set, use them; with only one set,
       fail with a message; with neither, run
       `python -m dropre_pipeline.schedule >> "$GITHUB_OUTPUT"`. Pass inputs
       through `env:` (`SEASON: ${{ inputs.season }}`), never by interpolating
       `${{ }}` into the script body. If nothing is due, later steps are skipped
       (`if: steps.decide.outputs.season != ''`) and the run succeeds.
    4. **Refresh:** `python -m dropre_pipeline.refresh` in `pipeline/` with
       `CDS_API_URL` and `CDS_API_KEY` from `secrets` as step `env`. A non-zero
       exit fails the run.
    5. **Commit data:** set the committer to `github-actions[bot]`
       (`41898799+github-actions[bot]@users.noreply.github.com`),
       `git add data/processed data/raw` (gitignore keeps only the manifests),
       and commit `data: scheduled climate data refresh` only when something
       is staged; then `git push origin HEAD:main`. This comes **before**
       issuing so the tree is clean and `model_version` is
       `random_forest@<sha of this data commit>`, not `-dirty`.
    6. **Issue:** `python -m dropre_pipeline.forecast --season "$SEASON" --year "$YEAR"`.
       A non-zero exit (missing climate month, hindcast, or file already
       issued) fails the run; the pushed data commit stays.
    7. **Commit forecast:** `git add data/forecasts`, commit
       `forecast: issue <year><season>`, `git push origin HEAD:main`.
  - No `git pull --rebase`: rebasing would change the data commit's SHA that
    `model_version` names. If `main` moved during the run, the push fails
    visibly and the user reruns by dispatch.

  **Done when** the file parses with PyYAML (available locally, not a project
  dependency) and has both cron strings, the dispatch inputs, `contents: write`,
  the main-branch guard, and the step order above; the full `python -m pytest`
  in `pipeline/` still passes.

- [x] **3. Documentation.** In `pipeline/README.md`:
  - Add a **Scheduled job** section: when it runs (UTC times, leap-year
    handling), what it runs and commits (two commits, in that order, and why),
    the repository secrets to add (`CDS_API_URL`, `CDS_API_KEY`), how to run it
    by hand (Actions tab -> Run workflow, with or without season/year), and what
    a failure means (no forecast, data commit may already be pushed; rerun by
    dispatch; a rerun after a successful issue fails because the file exists).
  - Known limits, stated plainly: GitHub may delay scheduled runs, and a run
    delayed past the issue date finds nothing due; GitHub disables schedules in
    a public repository after 60 days without activity; CHIRPS can lag, so the
    31 August run may fail for a missing July until CHIRPS publishes it (rerun
    by dispatch).
  - Replace "Committing is manual until the scheduled job (#17c)" and
    "Publishing is manual ... until the scheduled job (#17c)" with the scheduled
    behaviour; a manual local run still leaves committing to the person.
  - Add `python -m dropre_pipeline.schedule` to the command docs.

  **Done when** the README describes the job as built, and no "until #17c"
  wording remains (`grep -n "17c" pipeline/README.md` shows only accurate text).

## Files / areas

- New: `pipeline/dropre_pipeline/schedule.py`, `pipeline/tests/test_schedule.py`,
  `.github/workflows/forecast.yml`
- Edit: `pipeline/README.md`
- Read only: `pipeline/dropre_pipeline/features.py` (`issue_date`),
  `forecast.py` (`main`, `git_model_version`, `VERSIONED_PATHS`),
  `refresh.py` (`main`), `.gitignore` (tracked data paths), `.env.example`
  (already names the 17c secrets; no change needed)

## Data / contracts

- **`schedule` stdout:** exactly `season=<A|B>\nyear=<YYYY>\n` when due, empty
  otherwise; this is the `$GITHUB_OUTPUT` key=value format.
- **Forecast file:** unchanged from 17a. Written once by exclusive create; the
  job never deletes, rewrites or force-pushes. Commit path `data/forecasts/`.
- **Commits on `main`** by `github-actions[bot]`: at most one data commit and
  one forecast commit per run, data first. No AI attribution trailers.
- **Secrets:** read only as step `env` for the refresh step; never echoed.
  `GITHUB_TOKEN` with `contents: write` is the only other credential.
- **Dispatch inputs:** `season` limited to `A`/`B` by `choice`; `year` is passed
  via env and validated by `forecast.py` (`--year` is `type=int`).

## Testing

- `cd pipeline && python -m pytest` (baseline before this feature: 213 passed,
  about 5 minutes).
- New unit tests for `schedule.py` as in step 1.
- Workflow: local YAML parse and content check only. Proving the job on GitHub
  needs the branch on `main` and a manual dispatch, which pushes real commits;
  that is the user's decision and is not claimed by this feature's checks.

## Notes for the AI

- The overview locks the publishing model: "GitHub Actions cron job writes
  predictions and commits each forecast as issued". The job pushes straight to
  `main`; it does not open a pull request.
- Do not change `forecast.py`'s "never overwrite" rule or add `--force`
  anywhere. A second run for an issued season must fail.
- Keep workflow logic thin: date logic lives in `schedule.py` (tested), not in
  shell `date` arithmetic.
- `git status --porcelain -- pipeline data/processed` must be empty before
  step 6; if `refresh` touches anything else under those paths that the data
  commit does not stage, the version would be `-dirty`. `data/processed` is
  staged whole, so this holds.
- Do not run the real refresh or forecast while implementing; they download
  data and need CDS credentials.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10385,"specSha256":"575831a7c04784a09672b1e52d33213e366fd251880880bba3420a38e3334652","branch":"refs/heads/feature/schedule","head":"6cc037be77ba30382adde89a260a0c6f78c9c71b","baseRef":"refs/heads/main","baseCommit":"1689263c43580361ca82839f858720e78018b74c","sourceTree":"fdc0d4333da0cb1439f71253ff5689ea913453fe","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** 6cc037be77ba30382adde89a260a0c6f78c9c71b
**Base commit:** 1689263c43580361ca82839f858720e78018b74c
**Base ref:** main
**Spec hash:** 575831a7c04784a09672b1e52d33213e366fd251880880bba3420a38e3334652
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-16T18:42:17Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-16T18:48:02Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base main <target>`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, base and spec hash match the request; only review.md differs)
- `cd pipeline && python -m pytest -q tests/test_schedule.py`: pass (10 passed)
- `cd pipeline && python -m dropre_pipeline.schedule --date 2028-02-29` / `--date 2028-02-28`: pass (`season=B`/`year=2028`; nothing on stdout and exit 0 for the 28th)
- PyYAML parse of `.github/workflows/forecast.yml`: pass (both crons, step order as specified)
- `cd pipeline && python -m pytest -q`: pass (223 passed, 2 warnings)

### Evidence

- Delta reviewed: `.github/workflows/forecast.yml`, `pipeline/dropre_pipeline/schedule.py`, `pipeline/tests/test_schedule.py`, `pipeline/README.md`, spec diff; callers read: `forecast.py` (`git_model_version`, `VERSIONED_PATHS`, `load_inputs`), `refresh.py`, `climate_indices.py`/`drought_labels.py` write paths, `features.issue_date`/`LAG_DAYS`, `.gitignore`, `paths.py`
- Expression injection: no `${{ }}` inside any `run:` body; dispatch inputs and step outputs reach shell only via `env:`; year is checked against four digits before being written to `$GITHUB_OUTPUT`, season is a `choice`
- Secrets: `CDS_API_URL`/`CDS_API_KEY` are set only on the refresh step env and never echoed; workflow permission is `contents: write` only
- Step conditions: job guarded by `github.ref == 'refs/heads/main'` (origin default branch is `main`); later steps gated on `steps.decide.outputs.season != ''` with implicit `success()`, so a failed refresh or issue skips the commits after it
- Leap year: cron `0 6 28,29 2 *` plus `issue_date` month-end; 28 Feb 2028 yields nothing, 29 Feb 2028 yields B 2028, 28 Feb 2027 yields B 2027
- `model_version`: refresh writes only under `data/processed` (atomic tmp files removed) and manifests under `data/raw`; both are staged whole and committed before issuing, `__pycache__`/`*.egg-info` are ignored, index line endings are LF, so `git status --porcelain -- pipeline data/processed` is empty at issue time and the stamped SHA is the pushed, unrebased data commit
- Forecast inputs (`data/processed`, `data/evaluation/evaluation_results.json`, `pipeline/tiers.json`) are all tracked, so a fresh CI checkout has what `forecast.py` reads
- Git: commits by `github-actions[bot]`, `git push origin HEAD:main`, no rebase or force push; the forecast commit can only be empty if issuing produced no new file, which already fails the issue step

### Findings

- F-02 [P2] unverified: action major tags `@v7` not confirmable offline
- No P0 or P1 findings; F-01 (existing, P3 open) is context only and unchanged

### Remaining risk

- The workflow has not run on GitHub; scheduling, token push to `main`, the secrets and the CDS queue time within `timeout-minutes: 60` are proven only by a real dispatch on `main`
- Existence of `actions/checkout@v7` and `actions/setup-python@v7` not verified (F-02)
- Check was not required and was not run; no browser or runtime checks apply
- If `main` moves between the data push and the forecast push, the issued file is lost with the runner and a rerun issues it again with a new `created_at` (accepted in the spec; documented in the README)
- Missing CDS secrets surface as a traceback after the CHIRPS downloads (existing F-01), still a failed run with exit 1

## Try it now

Run or do:

```sh
cd pipeline
python -m dropre_pipeline.schedule --date 2028-02-29
python -m dropre_pipeline.schedule --date 2028-02-28
```

Expected:

```
season=B
year=2028
schedule: no forecast is issued on 2028-02-28
```

The first command prints the two lines; the second prints nothing to stdout and only the note on stderr. Both exit 0.

This proves:

The job's due-date decision: in a leap year Season B is issued on 29 February, and the 28 February run does nothing.
