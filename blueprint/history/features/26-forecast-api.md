# Feature: Forecast API

**From build-plan:** feature 26
**Build attempt:** 1
**Branch:** feature/forecast-api
**Status:** verified

## Goal

Give the frontend one read-only FastAPI backend that serves the archived forecast
files, the district data (names, provinces, boundaries, vulnerability, monthly
climate) and the cross-validated evaluation results. The files are read exactly
as the pipeline wrote them. The API never runs a model, never writes a file and
needs no secrets.

## In scope

- A `DATA_DIR` setting (pydantic-settings) that points the backend at the repo's
  `data/` folder. Locally it defaults to `<repo>/data`. In Docker Compose,
  `./data` is mounted read-only at `/data` with `DATA_DIR=/data`.
- Forecast endpoints: list the issued forecasts, and return one forecast's rows.
- District endpoints: the 30 districts with their province, the boundary
  GeoJSON, per-district vulnerability, and recent monthly climate.
- An evaluation endpoint with optional filters.
- Gzip compression for large responses (the 6.3 MB boundary file, the 1 MB
  evaluation file).
- Pydantic response models for every endpoint. Validated path and query
  parameters. Clear 404, 422 and 5xx responses.

## Out of scope

- Any frontend work: the map (#18), district pages (#19), track record (#20).
- Simplifying or reprojecting the boundary geometry, and vegetation (NDVI)
  series, which no processed table holds yet. See Open questions.
- Packaging the data for Render (the image does not COPY `data/`). Deployment is
  not a build-plan feature yet.
- Changing the pipeline, its file formats or `tiers.json`.
- Auth, rate limiting, caching layers, a database.

## Build loop

`workflow.stepReview` is `feature`: build the steps in order, keep the backend
tests green after each one, and review the whole feature at the end, not after
every step. `workflow.checkpointCommits` is `disabled`: make no commits during
`/implement`. `/complete` creates the single feature commit.

## Build steps

- [x] **1. Data folder setting and forecast endpoints.** Add `data_dir: Path` to
  `app/config.py`, defaulting to `Path(__file__).resolve().parents[2] / "data"`,
  and read it through a FastAPI dependency (`get_data_dir`) that tests override.
  Add `app/forecasts.py` with stdlib `csv` parsing (no pandas) and these routes:
  `GET /forecasts` and `GET /forecasts/{year}/{season}/{issue_date}`. Add
  `DATA_DIR` to `.env.example` (commented, with the default explained). In
  `docker-compose.yml`, add `DATA_DIR: /data` and the volume `./data:/data:ro`
  to the backend service.
  *Done when:* `python -m pytest` in `backend/` passes with tests against fixture
  forecast CSVs under `backend/tests/fixtures/`. The tests cover a sorted list,
  an empty list when the folder has no forecast files, ignored non-matching
  file names, one forecast's rows, 404 for a forecast that does not exist, 422
  for a bad season or date, and 500 with a short detail for a malformed file.
  `docker compose config` shows the mount.

- [x] **2. District endpoints.** Add `app/districts.py` with a duplicated
  `PROVINCES` mapping (30 names, copied from
  `pipeline/dropre_pipeline/reported_events.py`) and these routes:
  `GET /districts`, `GET /districts/boundaries`,
  `GET /districts/{district}/vulnerability` and
  `GET /districts/{district}/climate?months=`. Boundaries are served with
  `FileResponse` (no parsing). Add `GZipMiddleware` (minimum size 1000 bytes)
  in `app/main.py`.
  *Done when:* the tests pass. They cover the 30-name list with provinces, 404
  for an unknown district, vulnerability rows for seasons A and B with
  `main_crops` as a list, the last N climate months in date order, 422 for
  `months` outside 1-600, a gzip response when the client sends
  `Accept-Encoding: gzip`, and 500 with a short detail when a data file is
  missing. One test reads the real tracked boundary file and checks that its
  `shapeName` values equal the 30 names in `PROVINCES`.

- [x] **3. Evaluation endpoint.** Add `app/evaluation.py` with
  `GET /evaluation`. Optional filters: `scope`, `season`, `target`,
  `model_version`, `district`. It returns `split`, `reference_model` and the
  filtered `results`.
  *Done when:* the tests pass against a small fixture `evaluation_results.json`.
  They cover no filters (all results), each filter, combined filters, 422 for an
  invalid `scope`, `season` or `target`, 404 for an unknown `district`, and 500
  for a missing or malformed file.

- [x] **4. Docs and full check.** Update the backend section of `AGENTS.md`
  Commands only if a command changed (expected: none). Add a short endpoint list
  to `backend/` docs only if a README exists. Otherwise the OpenAPI page at
  `/docs` is the reference.
  *Done when:* `python -m pytest` passes in `backend/`, and
  `uvicorn app.main:app` started from `backend/` answers `GET /forecasts` with
  `[]` (the real `data/forecasts/` holds only `.gitkeep`) and `GET /districts`
  with 30 entries. Record that output as the evidence. `docker compose up` is
  run only if Docker is available. Do not claim it otherwise.

## Files / areas

- `backend/app/config.py`: add `data_dir`.
- `backend/app/main.py`: include routers, add `GZipMiddleware`.
- `backend/app/data.py` (new): `get_data_dir` dependency and a small helper that
  turns a missing or unreadable file into `HTTPException(500, detail=...)`.
- `backend/app/forecasts.py`, `backend/app/districts.py`,
  `backend/app/evaluation.py` (new): one `APIRouter` each, with its Pydantic
  models.
- `backend/tests/fixtures/` (new): small forecast CSVs, a vulnerability CSV, a
  climate CSV, a tiny boundaries GeoJSON and an evaluation JSON.
- `backend/tests/test_forecasts.py`, `test_districts.py`, `test_evaluation.py`
  (new).
- `docker-compose.yml`: backend `DATA_DIR` and the read-only `./data` mount.
- `.env.example`: `DATA_DIR`.
- Read only: `data/forecasts/`, `data/boundaries/geoBoundaries-RWA-ADM2.geojson`,
  `data/processed/vulnerability_district.csv`,
  `data/processed/climate_district_monthly.csv`,
  `data/evaluation/evaluation_results.json`.

## Data / contracts

All endpoints are `GET`, return JSON (except the boundaries file, which is
GeoJSON), and are public and read-only. Errors use FastAPI's
`{"detail": "<short message>"}` and never include a traceback or a file system
path. `season` is `A` | `B`. `target` is `moderate` | `severe`. The district is
the exact name as used in every data file (for example `Bugesera`). Matching is
case-sensitive. An unknown district returns 404 `{"detail": "Unknown district"}`.

**Forecast files** (source of truth: `pipeline/dropre_pipeline/forecast.py`).
The file name is `forecast_<year><season>_<issue_date>.csv`, matched by
`^forecast_(\d{4})([AB])_(\d{4}-\d{2}-\d{2})\.csv$`. Other files are ignored.
The columns are `district, season, year, issue_date, target, probability,
prob_low, prob_high, historical_rate, has_skill, tier, model_version,
data_as_of, created_at`. `has_skill` is written by pandas as `True`/`False`.

- `GET /forecasts` returns `ForecastSummary[]`, newest first (by `issue_date`,
  then `year`, then `season`): `{year: int, season, issue_date: date,
  model_version: str, data_as_of: date, created_at: str}`. The metadata comes
  from the file's first row. The response is `[]` when no forecast exists. This
  is today's real state, and the frontend must handle it.
- `GET /forecasts/{year}/{season}/{issue_date}` returns
  `{year, season, issue_date, model_version, data_as_of, created_at, rows:
  ForecastRow[]}`. `ForecastRow` is `{district, target, probability: float,
  prob_low: float, prob_high: float, historical_rate: float, has_skill: bool,
  tier: "Normal"|"Watch"|"Alert"|"Warning"}`. Rows keep file order. Status
  codes: 404 when no such file, 422 for an invalid path value, and 500
  `{"detail": "Forecast file is unreadable"}` when a row fails to parse or its
  metadata is inconsistent.

**Districts.**

- `GET /districts` returns `[{name, province}]`, sorted by name, from the
  duplicated `PROVINCES` constant.
- `GET /districts/boundaries` returns the tracked GeoJSON file unchanged
  (`application/geo+json`, gzip when accepted). Its `shapeName` property is the
  district name.
- `GET /districts/{district}/vulnerability` returns
  `[{season, very_high_pct, high_pct, moderate_pct, low_pct, very_low_pct,
  drought_susceptibility_share, irrigating_farmers_share,
  irrigation_sas_year: int, main_crops: list[str], atlas_year: int}]`, one per
  season, from `data/processed/vulnerability_district.csv`. `main_crops` is
  split on `;`. The six atlas fields (`*_pct`, `drought_susceptibility_share`)
  are `float | null`: the atlas does not publish Rwamagana Season B
  (`data/vulnerability/README.md`), and the UI shows "not available" there.
  This was found while checking the real data in step 4.
- `GET /districts/{district}/climate?months=12` takes `months` as an int from 1
  to 600 (default 12). It returns the last `months` rows for that district from
  `data/processed/climate_district_monthly.csv`, oldest first: `[{year, month,
  rain_mm, temp_c, rh_pct, vpd_kpa, soil_m3_l1, soil_m3_l2}]` (floats, null when
  empty).

**Evaluation** (`data/evaluation/evaluation_results.json`, written by
`pipeline/dropre_pipeline/evaluation.py`).

- `GET /evaluation?scope=&season=&target=&model_version=&district=` takes
  `scope` as `overall` | `decade` | `district`. All filters are optional and
  combine with AND. It returns `{split: {scheme, block_years, folds:
  list[list[int]]}, reference_model: str, results: EvaluationResult[]}`.
  `EvaluationResult` mirrors the file's keys: `model_version, season, target,
  scope, district (nullable), decade (nullable), test_years, n, n_events, brier,
  brier_skill_score, baseline, reliability_bins (nullable list of {bin_low,
  bin_high, count, mean_forecast, observed_frequency}), average_precision,
  base_rate, pr_curve (nullable list of {recall, precision}), hits, misses,
  false_alarms, correct_negatives`. Before writing the model, check which fields
  can be null in the real file, and type them to match.

**Files are read on every request.** No in-process cache: the files are small
or streamed, and a newly issued forecast shows up without a restart.

## Testing

`python -m pytest` in `backend/` is the gate for every step. Tests use
`TestClient` with `app.dependency_overrides[get_data_dir]` pointed at
`backend/tests/fixtures/` (or a `tmp_path` copy for the empty-folder and
malformed-file cases). They never read the real `data/forecasts/`. One test
reads the real tracked boundary file to lock the district list. The existing
`test_health.py` stays green. There are no frontend or browser tests.

## Notes for the AI

- Keep `backend/` independent of `pipeline/`: copy `PROVINCES` and the forecast
  column names. Do not import them.
- Add no dependencies. `csv`, `json`, `pathlib` and the installed FastAPI and
  Starlette (`GZipMiddleware`, `FileResponse`) are enough. Check
  `requirements.txt` before assuming otherwise.
- The overview's data model says `district_id`. The real files key on the
  district name in a `district` column. Follow the files.
- `backend/.dockerignore` excludes `tests`. That is fine. Fixtures are for tests
  only.
- The UI needs "data dates, model version" on every screen. The forecast
  responses carry `model_version` and `data_as_of`, so do not drop them.
- The Dockerfile is unchanged. Data comes from the Compose mount, not the image.

## Open questions

Neither blocks implementation. The defaults above are reversible.

1. **Boundary size.** The district GeoJSON is 6.3 MB, which conflicts with
   "light pages for slow connections". This feature serves it gzipped and
   unchanged. A simplified boundary file (a pipeline step) can replace it before
   or during #18 without changing the route.
2. **Render packaging.** On Render, the image would need `data/` copied in, or
   another source. That is decided when deployment is planned.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12190,"specSha256":"45c2365426e92e34ce0d912a1e98c547183874be774592a994f0565a0435fc1d","branch":"refs/heads/feature/forecast-api","head":"28086431f4b404a356a3ff23054f84a080488b2a","baseRef":"refs/heads/main","baseCommit":"28086431f4b404a356a3ff23054f84a080488b2a","sourceTree":"11a7d91ee12379e1b1b7bff0dbad00e4d7b66e14","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

```
cd backend
uvicorn app.main:app --port 8000
curl http://localhost:8000/districts/Rwamagana/vulnerability
```

Expected:

Status 200 with two rows. Season A has `very_high_pct` 0.0, `high_pct` 0.0,
`moderate_pct` 5.0, `low_pct` 81.0, `very_low_pct` 15.0,
`irrigating_farmers_share` 0.1717 and `main_crops` `["beans","maize","banana"]`.
Season B has all six atlas fields `null`, `irrigating_farmers_share` 0.1525 and
`main_crops` `["beans","sorghum","banana"]`.

This proves:

The API reads the real vulnerability table, splits the crop list, and returns
`null` where the atlas publishes no values.
