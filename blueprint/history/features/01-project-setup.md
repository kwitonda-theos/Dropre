# Feature: Project setup

**From build-plan:** feature 1
**Build attempt:** 1
**Branch:** feature/project-setup
**Status:** verified

## Goal

Make the repository match the agreed architecture before any data work starts.
The scaffold still has a live-model service (`ml-service/` with `/predict`) and
Postgres, both dropped by the plan. Remove them. Then add a home for the data
and modelling pipeline: folders for raw data, features, models and forecasts,
and a pinned pipeline requirements file. The result is a Next.js frontend plus a
FastAPI backend with no database, and an empty but runnable `pipeline/`.

## In scope

- Delete `ml-service/` entirely (app, tests, Dockerfile, requirements, models folder).
- Remove the `db` and `ml-service` services and the `pgdata` volume from
  `docker-compose.yml`. Backend no longer depends on them.
- Backend: drop the `/health/ml` route, the `ml_service_url` and `database_url`
  settings, and the `sqlalchemy` and `psycopg` dependencies.
- `.env.example`: remove the Postgres variables.
- Add the pipeline layout (see Files / areas) with a pinned `pipeline/requirements.txt`
  and one passing pytest.
- `.gitignore`: ignore the new derived-data and model-binary folders; keep
  `data/forecasts/` tracked.
- Update `AGENTS.md` (project description, Commands, Tests line), the Architecture,
  Python and ML model sections of `blueprint/context/coding-standards.md`, and
  `README.md` so none of them mention `ml-service/`, `/predict` or Postgres.

## Out of scope

- Any data download, district boundaries, labels or model code (features #3-#13).
- The forecast API endpoints and serving `data/forecasts/` from the backend (#26).
- The GitHub Actions cron job (#17) and any CI workflow.
- Data-access clients (`cdsapi`, `earthengine-api`) and their env vars: added with
  #4/#5 when first used.
- Frontend changes, and porting `prototypes/theme.css` (first UI feature, #18).
- Hosting setup (Vercel, Render).

## Build loop

- `workflow.stepReview` is `feature`: build all steps, then stop once for review
  of the whole feature.
- `workflow.checkpointCommits` is `disabled`: no commits per step. `/complete`
  makes the single feature commit.
- Work on branch `feature/project-setup`, created from `main`.

## Build steps

- [x] **1. Remove the ML service.** Delete `ml-service/`. In `docker-compose.yml`
  remove the `ml-service` service and the backend's `ML_SERVICE_URL` env var and
  `ml-service` `depends_on` entry. In `backend/app/main.py` remove `/health/ml`
  and the now-unused `httpx` and `HTTPException` imports. Remove `ml_service_url`
  from `backend/app/config.py`. Keep `httpx` in `backend/requirements.txt`:
  FastAPI's `TestClient` needs it.
  *Done when:* `ml-service/` is gone, `grep -ri "ml.service\|ML_SERVICE" backend docker-compose.yml`
  finds nothing, and `cd backend && python -m pytest` passes.

- [x] **2. Remove Postgres.** Remove the `db` service, the `pgdata` volume and the
  backend's `DATABASE_URL` env var and `db` `depends_on` entry from
  `docker-compose.yml`. Remove `database_url` from `config.py` and `sqlalchemy`
  and `psycopg[binary]` from `backend/requirements.txt`. Replace `.env.example`'s
  Postgres variables with a comment saying that no variables are needed yet.
  *Done when:* `docker compose config` succeeds and lists only `backend` and
  `frontend`; `grep -ri "postgres\|sqlalchemy\|psycopg\|database_url" backend docker-compose.yml .env.example`
  finds nothing; backend tests pass.

- [x] **3. Add the pipeline layout.** Create the folders below, with a `.gitkeep`
  in each empty one, and update `.gitignore`:
  replace the `ml-service/models/*` lines with `models/*` plus `!models/.gitkeep`,
  add `data/features/*` plus `!data/features/.gitkeep`, and leave `data/forecasts/`
  tracked. Add `pipeline/dropre_pipeline/paths.py` exposing `REPO_ROOT`,
  `RAW_DIR`, `FEATURES_DIR`, `MODELS_DIR` and `FORECASTS_DIR` as `pathlib.Path`
  constants derived from the file's own location (no env vars, no I/O at import).
  Add `pipeline/tests/test_paths.py` checking that each constant is absolute, sits
  under `REPO_ROOT`, and points at the expected folder name.
  *Done when:* `cd pipeline && python -m pytest` passes; `git check-ignore`
  reports `data/features/x.parquet` and `models/x.joblib` as ignored and
  `data/forecasts/x.parquet` as not ignored.

- [x] **4. Pin the pipeline requirements.** Write `pipeline/requirements.txt` with
  exact `==` pins, resolved for **Python 3.12** (the project's version; the local
  `myvenv` is 3.15, so do not resolve there). Resolve inside a `python:3.12-slim`
  container: install the unpinned top-level set, then pin each one to the
  installed version. Top-level set, from plan §5: `pandas`, `pyarrow`, `geopandas`,
  `xarray`, `rasterio`, `scikit-learn`, `xgboost`, `joblib`, `pytest`. Record the
  resolve command and date in `pipeline/README.md`.
  Prerequisite: Docker Desktop must be running (its daemon was not running when
  this spec was written). If Docker cannot be used, stop and ask rather than
  pinning versions that were never installed.
  *Done when:* `pip install -r pipeline/requirements.txt` succeeds in a fresh
  `python:3.12-slim` container and `python -m pytest` passes there for `pipeline/`.

- [x] **5. Update the docs.** `AGENTS.md`: describe the stack as frontend +
  backend (FastAPI serving precomputed forecast files, no database) + `pipeline/`;
  remove the ML-service command block and the 8001/5432 URLs; add a
  **Pipeline** block (`cd pipeline`, install, test); set the Tests line to pytest
  for `backend/` and `pipeline/`. `coding-standards.md`: rewrite Architecture
  (browser -> backend -> forecast files; pipeline writes them; no database),
  remove the SQLAlchemy/migrations bullet, update the downstream-failure bullet
  to cover missing or unreadable forecast files, and in ML model state that
  training lives in `pipeline/`, binaries in `models/` (gitignored), raw data in
  `datasets/`, and the probability and `model_version` rules apply to forecast
  files. Resolve the "training code location" TODO. `README.md`: one short
  paragraph on the layout and how to run it.
  *Done when:* `grep -rn "ml-service\|ML service\|/predict\|Postgres\|8001\|5432" AGENTS.md README.md blueprint/context/coding-standards.md`
  finds nothing, and `docker compose up --build` starts `backend` (healthy on
  `/health`) and `frontend` on :3000, if Docker is running.

## Files / areas

| Path | Change |
|---|---|
| `ml-service/` | Delete |
| `docker-compose.yml` | Only `backend` and `frontend`; no volumes |
| `backend/app/main.py`, `backend/app/config.py` | Drop ML and database wiring; keep `/health` and CORS |
| `backend/requirements.txt` | Drop `sqlalchemy`, `psycopg[binary]` |
| `.env.example`, `.gitignore` | As in steps 2-3 |
| `datasets/` | Existing, gitignored: **the raw-data folder** (re-creatable downloads; holds the survey tables) |
| `data/features/` | New: derived feature tables (gitignored, re-creatable) |
| `data/forecasts/` | New: archived forecasts as issued (**tracked**; served by #26) |
| `models/` | New: trained model binaries (gitignored) |
| `pipeline/` | New: `requirements.txt`, `README.md`, `dropre_pipeline/__init__.py`, `dropre_pipeline/paths.py`, `tests/test_paths.py` |
| `AGENTS.md`, `README.md`, `blueprint/context/coding-standards.md` | Docs as in step 5 |

## Data / contracts

- `GET /health` on the backend stays exactly as is: `200 {"status": "ok", "service": "backend"}`.
  It is the deployment health check.
- `GET /health/ml` is removed (404 afterwards). Nothing in `frontend/` calls it.
- No stored data, file formats or API contracts are introduced. `paths.py` only
  names folders; forecast file format is set in #17.

## Testing

- `cd backend && python -m pytest`: existing `test_health` must keep passing.
- `cd pipeline && python -m pytest`: new `test_paths.py` (pure, no I/O beyond
  path arithmetic).
- `docker compose config`, and `docker compose up --build` when Docker is
  running. Not having run the live stack must be reported, not claimed.
- No frontend runner exists; the frontend is untouched.

## Notes for the AI

- The local `myvenv` is Python 3.15.1; the Dockerfiles and plan use 3.12. Run
  backend and pipeline tests locally only if their dependencies install there;
  the authoritative check for pinned pipeline requirements is the 3.12 container.
- Reuse `datasets/` as the raw-data folder rather than creating `data/raw/`: it
  already exists, is gitignored and holds the user's survey tables. Do not move
  or delete anything inside it.
- `myvenv/` is the user's local virtualenv: leave it alone.
- Do not touch `prototypes/` or `blueprint/context/project-overview.md`.
- Keep `pipeline/` free of any data-source or model code: later features add it.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8958,"specSha256":"40d3a553fcbb319ae1d07e1dbdf0765cb60151f54466437865cd93633d32d104","branch":"refs/heads/feature/project-setup","head":"318f078fac4545673b524100bc614f060596f353","baseRef":"refs/heads/main","baseCommit":"318f078fac4545673b524100bc614f060596f353","sourceTree":"94d0a6febd0015751e3f6e142d34e4c179fa7d6f","landing":"local-merge","absentOptional":[]} -->

## Try it now

1. Run `docker compose up --build`.
2. Open http://localhost:8000/health. Expect `{"status":"ok","service":"backend"}`.
3. Open http://localhost:8000/health/ml. Expect 404 Not Found: the ML service link is gone.
4. Open http://localhost:3000. The frontend still loads.
