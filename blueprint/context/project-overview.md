# Dropre (DroPre) - Project Overview

<!-- blueprint:source-hash f738093dbdc066b8c9e4be20d467d1234a66da3c5a93c27edf2cc4779b6a354f -->

> Seasonal drought-probability forecasts for Rwanda's 30 districts (Seasons A and B), shown on a map-first planning dashboard. Decision support, not an official warning.

## Problem

Rwandan farming depends on two rainy seasons, and drought repeatedly hits some districts, especially in the Eastern Province (2016 crop losses, 2021 relief in all seven eastern districts, 2025 aid to 23,000+ Kayonza families, dry spells reported 30 Nov 2026). Planners need to know **before a season starts** which districts face an unusually high chance of rainfall drought so they can adjust seed, planting dates, irrigation and relief. Existing tools (East Africa Drought Watch, Meteo Rwanda forecasts) do not give district probabilities with a documented track record.

**Out of scope (v1):** official warnings, crop-yield forecasts, Season C (Jul-Sep), farmer- or plot-level predictions, LSTM/deep learning (tree models only).

## Users

Planners, not farmers. All are assumptions to validate by interview before designing screens; the institutional partner is not yet known.

- **MINAGRI / RAB** - seed, input and extension planning.
- **MINEMA** - early preparedness and relief planning.
- **Meteo Rwanda** - climate data owner; likely forecast reviewer.
- **District agriculture officers** - act on district-level risk.

Farmers are reached indirectly via extension staff and existing SMS channels (34% household smartphone ownership, 2024). No access tiers: the public app has no accounts.

## Usage model

- **Scale:** 30 districts x 2 seasons/year x ~45 years of history - roughly 45 examples per season is the main modelling limit.
- **Reachability / data:** public app shows district aggregates only; collects no personal data.
- **Survey microdata:** private; never in the repo or public app. Before publishing derived aggregates, check NISR terms (no redistribution, re-identification or linking of NISR datasets) and sampling noise (20-68 segments per district).
- **Human gate:** a meteorologist or agronomist approves any escalation before it goes out.
- **Timeline:** private trial forecast for Season B 2027; first supervised use end of August 2027.
- **Compliance trigger:** if phone numbers or farmer records are ever collected, Law 058/2021 (registration, local storage) applies.
- **Non-requirements (MVP):** no live model server, no user accounts or farmer logins, no SMS/voice delivery, no yield forecasting.
- **Not established:** user count, host, availability and audit requirements.

## Features

In build-plan order. **Headline:** #18 dashboard map, backed by the calibrated Random Forest (#12-#14). #26 is placed between #17 and #18 in build order.

**Data foundation**
1. **Project setup** - remove `ml-service/` and Postgres from the scaffold; add raw-data, features, models and forecasts folders; pinned pipeline requirements.
3. **District boundaries** - load 30 district polygons; verify clean joins to every dataset.
4. **Rainfall** - CHIRPS v3 averaged to districts, cropland-weighted.
5. **Temperature, humidity, soil moisture, vegetation** - ERA5-Land per district, derived humidity and VPD, plus NDVI for display.
6. **Climate indices** - Nino 3.4 / ONI and Indian Ocean Dipole (DMI) monthly series.
7. **Drought labels** - merged monthly district climate table; monthly SPI/SPEI (1, 3, 4, 6, 12 months); Season A (Sep-Dec) and B (Mar-May) labels: moderate SPI <= -1, severe <= -1.5.
8. **Label checks** - compare labels with reported drought events and survey yield shortfalls.

**Modelling**
9. **Features** - leak-free inputs, each dated before the season's issue date.
10. **Baselines** - historical rate, persistence, logistic regression.
11. **Testing framework** - year-blocked splits; Brier skill score, reliability diagrams, precision-recall.
12. **Random Forest** - first model, tuned only inside training years.
13. **XGBoost** - compared against RF and baselines; scored below RF on all four season/target scores.
14. **Calibration and tiers** - calibrate the Random Forest (chosen over XGBoost in #13); where it has no skill over the historical rate (as in Season B), show the historical rate; tiers from provisional thresholds in a settings file.
15. **Rainfall validation** - CHIRPS v3 vs Meteo Rwanda stations once data arrives.
16. **Vulnerability layer** - risk-atlas susceptibility, irrigation, main crops; shown separately from the forecast.
17. **Prediction pipeline** - GitHub Actions cron job writes predictions and commits each forecast as issued.
26. **Forecast API** - FastAPI backend serves archived forecast files, district data and evaluation results to the frontend.

**Dashboard**
18. **Dashboard map** - 30 districts coloured by risk tier; season and issue-date selectors; all text in translation files, English first.
19. **District pages** - probability and range, recent conditions, vulnerability, suggested action.
20. **Track-record page** - hits, misses, false alarms vs baselines.
21. **District briefs and Kinyarwanda** - one-page downloads in both languages, plus Kinyarwanda for all screens, checked by a native speaker.

**Extensions**
22. **Extra inputs** - test seasonal forecasts, vegetation, satellite soil moisture as model inputs; kept only if skill improves.
23. **In-season updates** - 10-day dry-spell and onset monitoring that can alert even when the outlook is wet.

**Not features** (IDs 2, 24, 25 retired; never reuse)
- Pre-build: request Meteo Rwanda data; register for survey microdata (was #2).
- Milestones: agree final thresholds with users (after #14); private Season B 2027 trial (was #24); supervised launch end of August 2027 (was #25).

## Data model

Keys shared by most tables: `district_id`, `season` (`A` | `B`), `year`. Storage is CSV and GeoJSON files. Raw downloads are re-creatable and kept out of the repo. No database server; the backend reads these files.

### District (GeoJSON)
- `district_id` (str, stable code) - join key for every table
- `name` (str), `province` (str)
- `geometry` (polygon)

> Locked by #3: every later dataset must join on `district_id`.

### ClimateObservation
- `district_id` (FK District), `variable` (enum: rainfall, temperature, humidity, vpd, soil_moisture, vegetation)
- `period_start` (date), `step` (enum: dekad, month)
- `value` (float), `unit` (str), `source` (str: CHIRPS v3, ERA5-Land, ...)

### ClimateIndex
- `index_name` (enum: nino34_oni, iod_dmi)
- `month` (date), `value` (float)

### SurveyDistrictAggregate (derived only; microdata never stored in app)
- `district_id`, `season`, `year`, `crop` (str)
- `area_ha`, `yield_t_ha`, `production_t` (float)
- `irrigated_share`, `input_use` (float) - fields > TODO pending survey schema
- `n_segments` (int) - sample size, for noise flagging

### ClimateDistrictMonthly (merged table, #7)
- `district_id`, `year`, `month` (int)
- `rain_mm`, `temp_c`, `rh_pct`, `vpd_kpa`, `soil_moisture` (float), `pet_mm` (float, for SPEI)

### StandardizedIndexMonthly (#7; rainfall inputs for the models)
- `district_id`, `year`, `month` (int)
- `spi_1`, `spi_3`, `spi_4`, `spi_6`, `spi_12` and `spei_*` at the same scales (float, nullable)

### DroughtLabel
- `district_id`, `season`, `year` - Season A = Sep-Dec rains, Season B = Mar-May rains
- `spi` (float), `spei` (float, nullable) - fitted against all years from 1981
- `drought_moderate_or_worse` (bool, `spi <= -1`), `drought_severe_or_worse` (bool, `spi <= -1.5`)
- `check_status` (enum: unchecked, matches_report, conflicts) - from #8

### ReportedDroughtEvent (label checks only)
- `district_id` (nullable for province-wide), `season`, `year`
- `source` (str), `description` (str), `url` (str)

### FeatureRow
- `district_id`, `season`, `year`, `issue_date` (date)
- `feature_name` (str), `value` (float), `known_at` (date, must be <= `issue_date`)

> Locked by #9: `known_at <= issue_date` is the leak-free guarantee.

### Forecast (archived exactly as issued; append-only)
- `district_id`, `season`, `year`, `issue_date`
- `probability` (float 0-1), `prob_low`, `prob_high` (float) - range
- `tier` (enum: Normal, Watch, Alert, Warning) - thresholds set in #14
- `has_skill` (bool) - if false, UI shows historical rate instead
- `historical_rate` (float)
- `model_version` (str), `data_as_of` (date), `created_at` (timestamp)

> Locked by #17: issued forecasts are never rewritten.

### EvaluationResult
- `model_version`, `season`, `district_id` (nullable for overall), `test_years` (list[int])
- `brier`, `brier_skill_score` (float), `baseline` (enum: historical_rate, persistence, logistic)
- `reliability_bins` (json), `hits`, `misses`, `false_alarms`, `correct_negatives` (int)

### VulnerabilityProfile
- `district_id`
- `drought_susceptibility` (float/category, risk atlas), `irrigated_share` (float), `main_crops` (list[str])

## Tech stack

Data and model choices are proposals in the plan; the app architecture is decided.

- **Python + pandas, geopandas, xarray, rasterio** - download and district averaging.
- **CHIRPS v3; ERA5-Land via Earth Engine or Copernicus CDS** - climate inputs; small text files for indices.
- **scikit-learn + XGBoost** - Random Forest, calibration, XGBoost; no GPU/deep learning.
- **CSV + GeoJSON** - storage; no database server per plan.
- **Next.js** (`frontend/`) - dashboard UI with district choropleth map.
- **FastAPI** (`backend/`) - read-only API over precomputed, archived forecast files; never runs the model live.
- **GitHub Actions cron** - runs the pipeline, commits predictions; every forecast archived in git.

## Monetization

Not in v1: public-interest tool, no revenue. Possible routes to discuss with a partner: grants, government/development-partner contract, institutional host (Meteo Rwanda, MINAGRI). Survey microdata is limited to statistical/scientific research and some datasets (e.g. EM-DAT) have separate terms - check every licence before paid or commercial use.

## UI/UX

Calm, plain, map-first planning tool, not a weather app. Light pages for slow connections; prints cleanly.

- Every screen: data dates, model version, and "decision support, not an official warning".
- Colour-blind-safe tier scale with tier names printed on the map (not colour alone).
- Honesty: where the model has no skill for a season/district, say so and show the historical rate.
- Tiers: provisional thresholds relative to the historical rate (e.g. Watch 1.5x, Alert 2x, Warning 3x), in a settings file, finalised with users.
- Suggested action: fixed text per tier and season, reviewed by an agronomist.
- Language: all screens English and Kinyarwanda; all text in translation files from the start; English ships first, Kinyarwanda after native-speaker review (incl. season names).

Screens (route paths proposed, not in the plans):

- `/` - map of 30 districts by risk tier; season and issue-date selectors.
- `/districts/[district]` - probability and range, small charts of recent rainfall/soil moisture/vegetation, vulnerability, short suggested action.
- `/track-record` - hits, misses, false alarms vs baselines.
- District brief - printable one-page download, English and Kinyarwanda.

## Deployment

Prototype hosting; an institutional host is needed for real use (Docker setup moves unchanged).

- **Frontend:** Next.js on Vercel (free).
- **Backend:** FastAPI on Render free tier (sleeps when idle), reading precomputed forecast files.
- **Health check:** backend `/health`.
- **Local:** `docker compose up --build` (frontend :3000, backend :8000).
- **Env vars (pipeline job only, as GitHub Actions secrets):** `CDS_API_URL`, `CDS_API_KEY`, `EE_SERVICE_ACCOUNT_JSON`. The public app needs none of them.
- **Storage:** small CSV/GeoJSON files in the repo; object storage if they grow.
- **Schedule (GitHub Actions cron):** 10-day updates in season; seasonal forecasts at end of August (Season A) and end of February (Season B).
- **Domain:** > TODO.

## Open questions

> Resolve in the plans, then re-run /overview.

1. **Not yet specified:** survey aggregate schema (settle in #8 once microdata access is granted); user count, availability and audit needs (unknown; no design impact at current scale); domain.
