# Dropre pipeline

Data download, drought labels, features, model training and forecast issuing.
It runs as a scheduled job and writes files; it is not a server.

| Folder | Holds | In git |
|---|---|---|
| `data/raw/` | Raw downloads (re-creatable) | Only `manifest.csv` files |
| `data/features/` | Derived feature tables (re-creatable) | No |
| `models/` | Trained model binaries | No |
| `data/forecasts/` | Forecasts archived exactly as issued; the backend serves these | Yes |

`dropre_pipeline/paths.py` names these folders.

## Run

Python 3.12, from this folder:

```sh
pip install -r requirements.txt
python -m pytest
```

## Data refresh

```sh
python -m dropre_pipeline.refresh
```

Brings the tracked climate tables up to the latest month the sources have
published, then rebuilds everything derived from them. It needs no raw history
on disk: only months after the last stored one are downloaded.

1. **CHIRPS v3 rainfall:** for each month after the last one in
   `data/processed/rainfall_district.csv`, up to the previous calendar month,
   downloads `chirps-v3.0.YYYY.MM.tif` from
   `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/`. It
   averages the file to the 30 districts with `district_rainfall.py` and
   appends the rows. The first HTTP 404 is the latest month and stops the loop.
   A 429 (too many requests) is retried once after a minute. Any other error
   fails the run.
2. **ERA5-Land:** one CDS request (`reanalysis-era5-land-monthly-means`, the
   same 4 variables and area as the existing files) covers the **last 3 stored
   months** and every later month up to the previous calendar month. The last
   months are preliminary (ERA5T) and can be revised, so the 3 stored months
   are replaced. CDS answers with a file that simply lacks the months it has not
   published; those are not stored. Rows are averaged with
   `district_era5land.py`.
3. **ESA CCI satellite soil moisture:** the months after the last one in
   `data/processed/cci_soil_moisture_district_monthly.csv`, up to the previous
   calendar month, through `district_cci_sm.fetch_cci` (same CDS client). ICDR
   months are not revised, so stored months are kept. A month CDS has not yet
   published is not stored, nor anything after it.
4. **ECMWF SEAS5 seasonal forecasts:** for each season whose forest uses
   `seas5_rain_anomaly` (Season B), every start released by now (from the 14th
   of the start month, see [Seasonal forecasts](#seasonal-forecasts)) and not
   yet in `data/processed/seas5_district_season.csv` is downloaded through
   `district_seas5.fetch_seas5` (same CDS client) and added. The February start
   is released before the Season B issue on the last day of February.
5. Nothing is written unless every source downloaded, every new month has all
   30 districts with no gap and every new forecast has a value for all 30
   districts. Then all four tables are written (atomically, in their
   existing format), and the command reruns
   [climate indices](#climate-indices) and [drought labels](#drought-labels).

**Credentials:** `CDS_API_URL` and `CDS_API_KEY` from the environment (the
[scheduled job](#scheduled-job)'s repository secrets); when unset, `cdsapi` reads `~/.cdsapirc`. The key
is never printed or written.

**Raw files:** downloads go to `data/raw/chirps3/monthly/`,
`data/raw/era5land/monthly/`, `data/raw/cci_sm/monthly/` and `data/raw/seas5/` (gitignored). Each download adds a row to that
folder's tracked `manifest.csv`. Running `district_era5land.py` on the whole
folder keeps the first copy of a month by file name, so an older 5-year file
wins over a later re-fetch of the same month.

**Labels can shift:** SPI/SPEI are refitted on all years, and potential
evaporation uses each district's all-years monthly mean temperature, so every
month's `pet_mm` and SPEI move a little when months are added. The command
prints how many existing labels changed a flag. The December 2026 refresh
changed 1 of 2,700 (Kayonza Season B 1996 became severe). Evaluation results
are not rerun.

**The two sources end at different months.** The climate table keeps only
months that both sources have, and the drought-label step warns about the
rest. CHIRPS final data usually lag ERA5-Land by a month or two.

**Committing:** the [scheduled job](#scheduled-job) commits the changed
`data/processed/` files and manifests itself. After a manual local run, review
them and commit them yourself. A run takes about 10 minutes, mostly the CHIRPS
downloads and the CDS queue.

## Climate indices

```sh
python -m dropre_pipeline.climate_indices
```

Downloads two public NOAA text files and writes
`data/processed/climate_indices.csv` (`index_name`, `month` as `YYYY-MM-DD`, `value`):

- `nino34_oni`: Oceanic Niño Index, the ANOM column of
  https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt
- `iod_dmi`: Dipole Mode Index from
  https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data
  (missing values dropped)

`month` is the first day of the **last** month whose data went into the value.
ONI is a three-month mean, so `DJF 1950` is stored as 1950-02-01 and `NDJ 1950`
as 1951-01-01, not under CPC's centre-month label. A value is never known before
its `month` has ended. Each run rewrites the file whole; a failed download leaves
the previous file in place.

## Satellite soil moisture

```sh
python -m dropre_pipeline.district_cci_sm
```

Downloads ESA CCI soil moisture from the Copernicus CDS and writes
`data/processed/cci_soil_moisture_district_monthly.csv` (tracked):
`district, year, month, sm_m3, valid_fraction`, one row per district and month
from November 1978. It downloads only months not already in
`data/raw/cci_sm/monthly/` (gitignored, about 430 MB for the full record), then
rebuilds the table from every file there. A first full download took about
50 minutes (12 CDS requests); `cdsapi` retries dropped connections by itself.

- **Product:** CDS dataset `satellite-soil-moisture`, variable
  `surface_soil_moisture_volumetric` (top 2-5 cm, m3/m3), `type_of_sensor`
  `combined`, `time_aggregation` `month_average`, global 0.25 degree grid.
  Licence CC-BY-4.0; cite *C3S, Soil moisture gridded data from 1978 to
  present, DOI 10.24381/cds.d7782f18*.
- **Records** (checked 2026-12-17; `RECORDS` in `district_cci_sm.py`): CDR
  `v202505` to December 2024, ICDR `v202505` from January 2025 to August 2026,
  ICDR `v202505_2` from September 2026. CDS flags `v202505` as broken from
  September 2026, so later months must use `v202505_2`. When CDS publishes a new
  CDR version, `RECORDS` needs updating by hand.
- **Lag:** November 2026 was in CDS on 17 December 2026, so a month is known
  17 days after it ends (`LAG_DAYS["cci_sm"]`): July for Season A, January for
  Season B.
- **District average:** the same cell weights as the other tables (share of each
  cell inside the district). `valid_fraction` is the share of the district with
  data; `sm_m3` is empty below 0.5. The product masks the same cells every
  month (Lake Kivu, dense forest), so **Rutsiro (7 %), Nyamasheke (19 %) and
  Karongi (28 %) are always empty**; Ngoma sits exactly at 0.5. Across all
  districts, 10-13 % of district-months are empty in every decade.

## Seasonal forecasts

```sh
python -m dropre_pipeline.district_seas5
```

Downloads ECMWF SEAS5 seasonal rainfall forecasts from the Copernicus CDS and
writes `data/processed/seas5_district_season.csv` (tracked):
`district, season, year, start_month, rain_mm, system`, one row per district,
season and year from 1981. `rain_mm` is the ensemble-mean forecast total for
the season's rain months (September to December for Season A, March to May for
Season B, as in the labels). It downloads only (season, year) pairs released
and not yet in the table, adds them and prints any still missing. Raw NetCDF
files go to `data/raw/seas5/` (gitignored) with a tracked `manifest.csv`. The
first full download (92 forecasts, 10 CDS requests of up to 10 years) took
about 75 minutes, mostly in the CDS queue.

- **Source:** CDS dataset `seasonal-monthly-single-levels`, licence CC-BY-4.0
  plus the C3S *additional licence to use non European contributions* (both
  must be accepted once on the CDS dataset page, or every request returns
  403). Cite *C3S, Seasonal forecast monthly statistics on single levels, DOI
  10.24381/cds.68dd14c3*, ECMWF SEAS5.
- **Request:** `originating_centre` `ecmwf`, `system` `51`, `variable`
  `total_precipitation`, `product_type` `monthly_mean`, the August start
  (`month` 08, `leadtime_month` 2-5) for Season A and the February start
  (`month` 02, `leadtime_month` 2-4) for Season B (lead 1 is the start month),
  `area` N 0 / W 28 / S -4 / E 32, `data_format` `netcdf`.
- **System and periods:** CDS offers system 5 up to 2022 and system 51 for
  every start from 1981. System 51 is the same model runs reprocessed after
  ECMWF's 2022 computer move (only the interpolation changed), so system 51 is
  used for every year. 1981-2016 are **hindcasts** (re-forecasts run after the
  fact with the same model, the standard way to evaluate a seasonal system;
  there is no other way to get them), 2017 on are real-time forecasts.
- **Ensemble:** `ensemble_mean` is offered only from 2017, so each member's
  monthly mean is downloaded and the members are averaged here. Hindcasts have
  **25 members**, real-time forecasts **51**. The ensemble mean keeps the two
  periods comparable. No bias correction.
- **Units:** `tprate`, the month's mean precipitation rate in m/s, times the
  seconds in that month times 1000 gives mm; the season's months are summed.
- **Coarse grid:** 1 degree. The request returns 4 x 4 cells and **5 cells
  cover Rwanda**, so neighbouring districts share cells. The cell weights are
  measured on a grid 20 times finer (`SUBDIVIDE`), otherwise small districts
  such as Kicukiro get no weight; every district gets a value.
- **Release date:** the CDS dataset page gives ECMWF's real-time release as the
  6th of the start month at 12 UTC; older C3S documentation gives the 13th at
  12 UTC. The later one is used: a start is known on the **14th**
  (`LAG_DAYS["seas5"] = 13`, counted from day 1 of the start month), so the
  August start is known for the 31 August issue and the February start for the
  end-of-February issue.

## Drought labels

```sh
python -m dropre_pipeline.drought_labels
```

Reads `data/processed/rainfall_district.csv`, `data/processed/era5land_district_monthly.csv`
and `data/boundaries/geoBoundaries-RWA-ADM2.geojson`, and writes three CSVs to
`data/processed/` (floats to 4 decimals; each run rewrites them):

| File | One row per | Columns |
|---|---|---|
| `climate_district_monthly.csv` | district, month | `district, year, month, rain_mm, rain_valid_fraction`, the ERA5-Land columns, `pet_mm` |
| `spi_district_monthly.csv` | district, month | `spi_1, spi_3, spi_4, spi_6, spi_12` and `spei_*` at the same scales |
| `drought_labels_season.csv` | district, season, year | `spi, spei, drought_moderate_or_worse, drought_severe_or_worse, check_status` |

The merge keeps rows found in both input tables and warns about the rest (usually
a spelling or year-range difference).

- **Seasons:** Season A is the September-December rains (`spi_4` at December),
  Season B the March-May rains (`spi_3` at May). `year` is the calendar year of
  the rains: Season A 2025 is September-December 2025.
- **Flags:** moderate or worse is SPI <= -1.0, severe or worse is SPI <= -1.5;
  empty when SPI is.
- **Reference period:** every fit uses all years in the data (1981 onwards), per
  district and calendar month. The first n-1 months of an n-month scale are empty.
- **SPI:** gamma fit on non-zero totals, mixed with the share of zero months.
- **SPEI:** rain minus potential evaporation, fitted with the generalized-logistic
  (three-parameter log-logistic) distribution by L-moments, as in the SPEI R package.
- **Potential evaporation:** Thornthwaite, from mean monthly temperature and the
  district's latitude (midpoint of its boundary), with FAO-56 day length.
- Values are clipped to [-3.09, 3.09].

**Reference years:** these files fit on all years, so the monthly SPI/SPEI carry
information from every year. That is fine for labels. Model inputs come from
`features.py`, which refits on the reference (training) years it is given.

## Features

```sh
python -m dropre_pipeline.features
```

Reads `data/processed/climate_district_monthly.csv` and
`data/processed/climate_indices.csv` and writes
`data/features/features_season.csv` (gitignored; each run rewrites it). It has
one row per district, season, year and feature:
`district, season, year, issue_date, feature_name, value, known_at`.

- **Issue dates:** Season A on 31 August, Season B on the last day of February,
  of the year of the rains.
- **Availability rule:** a month's value is known on its last day plus a
  publication lag. The lags are 30 days for the district climate table, 15 for
  ONI and 193 for DMI (`LAG_DAYS` in `features.py`, with the evidence). Each
  feature uses the latest month known by the issue date: for climate, July for
  Season A and December for Season B. Every row has `known_at <= issue_date`,
  and the command fails otherwise.
- **Features:** `oni_latest`, `oni_change_3m`, `dmi_latest`, `dmi_change_3m`
  (value 3 months earlier subtracted), district `spi_1`, `spi_3`, `spei_3`,
  `soil_l2_anomaly` (z-score of `soil_m3_l2` for the calendar month), and
  `prev_season_spi` / `prev_season_spei` (Season B of the same year for Season
  A; Season A of the year before for Season B). Missing inputs give an empty value.
- **Candidate input** (`CANDIDATE_FEATURES`): `cci_sm_anomaly`, the z-score of
  the [satellite soil moisture](#satellite-soil-moisture) for its calendar
  month, from the latest CCI month known by the issue date (July for Season A,
  January for Season B). It is built when the CCI table is passed to
  `build_features()` (the command passes it when the file exists) and is used
  only where [Extra inputs](#extra-inputs) kept it.
- **Candidate input** `seas5_rain_anomaly`: the [seasonal forecast](#seasonal-forecasts)
  total for the season as a z-score per district and season against the
  reference years (same minimum count and zero-spread rules as the soil
  anomalies). Season A uses the August start, Season B the February start of
  the same year. Its `known_at` is the release date (the 14th of the start
  month); it is empty when the forecast is missing or released after the issue
  date. It is built when the SEAS5 table is passed to `build_features()` (the
  command passes it when the file exists, and prints only the candidates whose
  tables were found).
- **Reference years:** SPI/SPEI fits and the soil anomalies use only the reference
  years passed to `build_features()`. The command uses all years, so the file is
  for inspection and final training. Evaluation must call
  `build_features(climate, indices, reference_years=train_years)` for each fold.
- Rows exist only where the climate table holds the latest known month. With
  climate data to December 2025, the last rows are Season A 2025 and Season B
  2026 (no label yet).

## Baselines

`dropre_pipeline/baselines.py` holds three reference forecasts that later models
must beat, each for two targets, `moderate` (`drought_moderate_or_worse`) and
`severe` (`drought_severe_or_worse`). They are scored by the evaluation command
below.

- `historical_rate`: share of training years with the target true, per district
  and season (plain frequency, so 0 for a district with no training events).
- `persistence`: logistic regression on `prev_season_spi` alone, per season,
  pooled over districts.
- `logistic`: logistic regression per season, pooled over districts, on
  `oni_latest`, `oni_change_3m`, `dmi_latest`, `dmi_change_3m`, `spi_1`, `spi_3`,
  `soil_l2_anomaly`, `prev_season_spi` (the SPEI near-duplicates are left out).

Both regressions use median imputation, standard scaling and scikit-learn's
default `LogisticRegression` (L2, `C=1.0`), so a row with missing inputs still
gets a probability.

## Random Forest

`dropre_pipeline/random_forest.py` holds the first real model, scored by the
evaluation command below as `random_forest`, for the same two targets.

- One scikit-learn `RandomForestClassifier` per season and target, pooled over
  districts, on all ten features plus, for Season B only, `cci_sm_anomaly` and
  `seas5_rain_anomaly` (`rf_features(season)`; see [Extra inputs](#extra-inputs)); missing values handled natively,
  `n_estimators=300`, `random_state=0`.
- **Tuning inside the training years only:** for each outer fold a grid search
  (`min_samples_leaf` 50, 100 or 200 × `max_depth` 3, 5 or none, with `max_features` `sqrt`) is scored by
  Brier score on inner folds that are 5-year blocks of the training years (8
  when one outer block is held out). The best candidate is refit on all the
  training years, then predicts the held-out block, which tuning never sees.
- **Inner-fold reference years:** the inner folds reuse the outer fold's
  features, whose SPI/soil reference period is all the outer training years, so
  an inner validation year sits inside its own reference period. That affects
  only which candidate is chosen, never the held-out block.
- The district is not an input; SPI is already standardized per district.
- The chosen hyperparameters are not saved. No model file is written: the
  final model is trained each time a forecast is issued (see
  [Issue a forecast](#issue-a-forecast)).

## XGBoost

`dropre_pipeline/xgboost_model.py` holds the second model, scored by the
evaluation command below as `xgboost`, for the same two targets, so it can be
compared with the Random Forest and the baselines on the same rows. The module
is not called `xgboost.py`, which would shadow the library.

- One `xgboost.XGBClassifier` per season and target, pooled over districts, on
  all ten features (missing values handled natively): `binary:logistic`, `hist`
  trees, 200 rounds at learning rate 0.05, `subsample` and `colsample_bytree`
  0.8, `random_state=0`.
- **Tuning inside the training years only:** the same scheme as the Random
  Forest, with the same inner folds (`random_forest.inner_splits`) and Brier
  scoring. The grid is `max_depth` 1, 2 or 3 × `min_child_weight` 10 or 50.
  These are shallow, heavily regularized trees, because there are only about 45
  independent years per season.
- The inner-fold reference-year note, no district input, and no saved
  hyperparameters or model file all apply as for the Random Forest.

## Calibration and tiers

`dropre_pipeline/calibration.py` adds `random_forest_calibrated`: the tuned
forest's best hyperparameters wrapped in scikit-learn's
`CalibratedClassifierCV(method="sigmoid", ensemble=False)`. The calibration
curve is fitted on out-of-fold predictions over the same 5-year inner blocks of
the training years, so the held-out block never reaches it. The forest is tuned
once per season and target and gives both the `random_forest` and the
`random_forest_calibrated` rows.

**Settings** live in [`tiers.json`](tiers.json) and are provisional until they
are agreed with users:

| Key | Value | Meaning |
|---|---|---|
| `tier_target` | `moderate` | the probability that sets a district's map tier |
| `thresholds` | Watch 1.5, Alert 2.0, Warning 3.0 | multiples of the reference rate |
| `drought_call_tier` | `Alert` | this tier and above count as a drought call |

**Tier rule** (`dropre_pipeline/tiers.py`):

- **Reference rate:** the district's historical rate for that season and target
  over the training years. Where that is 0, the reference is the mean of all
  districts' rates for that season and target over the same training years.
- **Tier:** the highest tier whose multiplier is at or below
  probability / reference. Below 1.5 the tier is `Normal`.

**Counts:** every evaluation result has `hits`, `misses`, `false_alarms` and
`correct_negatives` from each model's own tiers. The historical-rate model never
makes a call, because its ratio is always 1.

**Skill rule:** `has_skill(results, model, season, target)` is true when that
model's overall Brier skill score is above 0. Where it is false, the app shows
the historical rate. For `random_forest_calibrated` in the committed results:
Season A moderate and severe have skill; Season B moderate and severe do not.
For `random_forest`, the model the forecast uses, since Season B got satellite
soil moisture (feature 22a): Season A moderate and severe and **Season B
moderate** have skill; Season B severe does not. Season B moderate is the map
tier target, so Season B map tiers now come from the forest, not the
historical rate.

**Calibration made the forest worse** in all four season/target scores. See the
comparison table below. Its reliability bins point the wrong way: in Season B,
rows calibrated to about 6 % had droughts 61 % of the time. Whether to keep it,
calibrate differently, or calibrate the raw forest's probabilities is an open
decision.

## Extra inputs

```sh
python -m dropre_pipeline.extra_inputs cci_sm_anomaly
```

Tests whether a candidate input (`CANDIDATE_FEATURES` in `features.py`) improves
the Random Forest. One year-blocked cross-validation, as in
[Evaluation](#evaluation), fits per fold the forest on its current inputs for
that season and on those inputs plus the candidate, with the same grid and
seed, so both predict exactly the same rows. The historical rate is the skill
reference. The forest is built from the tables of every extra input it already
uses (`needed_inputs`), so "current" is the real current model: testing
`seas5_rain_anomaly` reads the CCI table too, because Season B's forest uses
`cci_sm_anomaly`. A missing table fails the run and names the file. A run
takes about 25-30 minutes on an 8-core machine.

**Keep rule** (decided for feature 22): the candidate is kept for a season only
if its overall Brier score is strictly lower than the current forest's for both
`moderate` and `severe`, compared unrounded. A tie or any worse target drops it
for that season. A kept input goes into `KEPT_EXTRA_FEATURES` in
`random_forest.py` by hand, and the evaluation is rerun.

Results go to `data/evaluation/extra_inputs.json` (tracked), keyed by
candidate; a rerun replaces only that candidate's entry. Per season: `kept`,
and per target `n`, `brier_current`, `brier_with`, `bss_current`, `bss_with`.

**Satellite soil moisture (`cci_sm_anomaly`), run of 17 December 2026**
(Brier / Brier skill score against the historical rate, n = 1,350 each):

| Season, target | Current forest | With `cci_sm_anomaly` |
|---|---|---|
| A moderate | 0.1166 / +0.029 | 0.1182 / +0.016 |
| A severe | 0.0661 / +0.037 | 0.0668 / +0.027 |
| B moderate | 0.1386 / -0.010 | 0.1355 / +0.013 |
| B severe | 0.0791 / -0.009 | 0.0791 / -0.008 |

**Decision:** dropped for Season A (both worse), **kept for Season B**. The
Season B severe gain is very small: the Brier scores differ only after the 4th
decimal. It passes the rule as written. A rerun on refreshed data could
reverse it.

**Seasonal rainfall forecast (`seas5_rain_anomaly`), run of 17 December 2026**
(same format; the current forest already includes `cci_sm_anomaly` for Season B):

| Season, target | Current forest | With `seas5_rain_anomaly` |
|---|---|---|
| A moderate | 0.1166 / +0.029 | 0.1164 / +0.030 |
| A severe | 0.0661 / +0.037 | 0.0661 / +0.036 |
| B moderate | 0.1355 / +0.013 | 0.1345 / +0.020 |
| B severe | 0.0791 / -0.008 | 0.0787 / -0.003 |

**Decision:** dropped for Season A (severe slightly worse; the Brier scores
differ only after the 4th decimal), **kept for Season B** (both targets
better). The gains are small. Season B severe still does not beat the
historical rate.

## Evaluation

```sh
python -m dropre_pipeline.evaluation
```

Reads `data/processed/climate_district_monthly.csv`,
`data/processed/climate_indices.csv`,
`data/processed/cci_soil_moisture_district_monthly.csv`,
`data/processed/seas5_district_season.csv` and `data/processed/drought_labels_season.csv`,
scores the baselines, the Random Forest (raw and calibrated) and XGBoost and
writes the files below. Each run rewrites both. A run takes about 15-30 minutes on
an 8-core machine, almost all of it the Random Forest tuning and calibration.
The tier counts use the settings in `tiers.json`, which is read before the run
starts.

| File | In git | Holds |
|---|---|---|
| `data/evaluation/evaluation_results.json` | Yes | scores per model, season and target |
| `data/features/predictions_blocked.csv` | No | out-of-sample probabilities: `district, season, year, target, model, probability, observed` |

**Splits:** the labelled years are cut into consecutive 5-year blocks from the
first labelled year (1981-85, ..., 2021-25). Each fold holds out one block, all
districts together, rebuilds the features with
`build_features(..., reference_years=other years)` and fits on the other years.
`cross_validate(climate, indices, labels, predict, folds)` takes any predictor
`predict(table, train_years, test_years)`; a model that tunes must do so inside
the training rows it is given. A (district, season, year) needs both a label and
a feature row, so Season B 1981 is absent (its latest known climate month,
December 1980, predates the data).

**Scores** (`results` in the JSON), per model, season and target, at three
`scope`s: `overall`, `district` and `decade` (1980 = 1981-89):

- `brier`: mean of (probability - observed)^2.
- `brier_skill_score`: 1 - brier / brier of `historical_rate` on the same rows;
  null when that reference Brier is 0. Above 0 means better than the historical rate.
- `n`, `n_events`, `base_rate`, `test_years`.
- Overall rows only: `reliability_bins` (10 equal-width bins, empty ones left out:
  `count`, `mean_forecast`, `observed_frequency`), `average_precision` and
  `pr_curve` (highest precision at recall >= 0.00, 0.05, ..., 1.00).
- `hits`, `misses`, `false_alarms`, `correct_negatives`: drought calls (tier at
  or above `drought_call_tier`) against observed droughts, at every scope. They
  sum to `n`. See Calibration and tiers.

The JSON has no timestamps and floats are rounded to 4 decimals, so rerunning on
the same data gives an identical file.

**Model comparison** (overall, out of sample, from the feature 22c run of 17
December 2026: Season B forest with `cci_sm_anomaly` and `seas5_rain_anomaly`,
labels after the December 2026 refresh, which added Season B 2026 and so a 2026
fold). Each cell
gives the Brier score, then the Brier skill score against the historical rate.
Every model is scored on the same rows, so the Brier scores compare directly:

| Model | A moderate | A severe | B moderate | B severe |
|---|---|---|---|---|
| historical_rate | 0.1200 / 0 | 0.0686 / 0 | 0.1372 / 0 | 0.0784 / 0 |
| persistence | 0.1144 / +0.047 | 0.0663 / +0.034 | 0.1353 / +0.014 | 0.0774 / +0.013 |
| logistic | 0.1409 / -0.174 | 0.0788 / -0.148 | 0.1444 / -0.053 | 0.0799 / -0.018 |
| random_forest | 0.1166 / +0.029 | 0.0661 / +0.037 | 0.1345 / +0.020 | 0.0787 / -0.003 |
| random_forest_calibrated | 0.1196 / +0.004 | 0.0673 / +0.020 | 0.1453 / -0.059 | 0.0830 / -0.059 |
| xgboost | 0.1193 / +0.006 | 0.0672 / +0.020 | 0.1523 / -0.110 | 0.0833 / -0.061 |

The raw Random Forest beats XGBoost and the calibrated forest on all four. Neither tree model beats
persistence except the forest on Season A severe and, since feature 22c, on
Season B moderate (0.1345 against 0.1353). The Season B forest beats the
historical rate on moderate but still not on severe, and persistence is better
on Season B severe. Only the Season B forest rows (raw and calibrated) changed
with feature 22c; `has_skill` is unchanged (Season B moderate yes, severe no).
Before feature 22c the Season B forest scored 0.1355 / +0.013 (moderate) and
0.0791 / -0.008 (severe); before feature 22a, 0.1389 / -0.012 and 0.0798 /
-0.003, on the labels before the December 2026 refresh.

Drought calls (Alert or above) as hits / misses / false alarms, overall:

| Model | A moderate | A severe | B moderate | B severe |
|---|---|---|---|---|
| persistence | 54 / 126 / 134 | 41 / 55 / 178 | 1 / 210 / 7 | 12 / 100 / 55 |
| logistic | 26 / 154 / 165 | 23 / 73 / 182 | 31 / 180 / 150 | 37 / 75 / 234 |
| random_forest | 29 / 151 / 120 | 31 / 65 / 160 | 21 / 190 / 38 | 17 / 95 / 118 |
| random_forest_calibrated | 14 / 166 / 66 | 19 / 77 / 134 | 1 / 210 / 31 | 7 / 105 / 89 |
| xgboost | 37 / 143 / 178 | 22 / 74 / 108 | 34 / 177 / 127 | 12 / 100 / 107 |

**Known limitation:** the labels come from `drought_labels_season.csv`, whose SPI
is fitted on all years, so a held-out year's label threshold includes that year.
They are kept as fixed truth: refitting them per fold would change the truth
between folds and make models incomparable.

## Issue a forecast

`dropre_pipeline/forecast.py` issues one season's drought forecast for all 30
districts and archives it in `data/forecasts/`.

```sh
python -m dropre_pipeline.forecast --season B --year 2027
```

| Option | Meaning |
|---|---|
| `--season` | `A` or `B` (required) |
| `--year` | year of the rains (required) |
| `--out-dir` | where to write the file; default `data/forecasts/` |

**Inputs:** `data/processed/climate_district_monthly.csv`,
`data/processed/climate_indices.csv`,
`data/processed/cci_soil_moisture_district_monthly.csv`,
`data/processed/seas5_district_season.csv`,
`data/processed/drought_labels_season.csv`,
`data/evaluation/evaluation_results.json` and [`tiers.json`](tiers.json).

**Climate data needed:** the features use the climate month before the issue
month, so issuing needs climate data up to **July** for Season A (issued 31
August) and **December** of the previous year for Season B (issued on the last
day of February). Season B also needs satellite soil moisture for **January**
and the SEAS5 forecast started in **February** of the same year for every
district (see [Extra inputs](#extra-inputs)). Without any of them, the command
fails and names the missing month and the command that fetches it. `data_as_of` still gives the climate month.
A season and year that already has labels is a hindcast and is refused.

**Rules:**

- **Model:** the raw tuned Random Forest (`random_forest.fit_random_forest`),
  not the calibrated one. It is fitted per target on the requested season's
  rows for every labelled year, on `rf_features(season)` (Season B adds
  `cci_sm_anomaly` and `seas5_rain_anomaly`), with features whose SPI/soil reference period is every
  climate year.
- **Range:** `prob_low` and `prob_high` are the 10th and 90th percentiles of
  the forest's per-tree probabilities. This is the spread between the trees,
  not a confidence interval.
- **Historical rate:** the district's share of labelled years with the target
  true, for that season and target.
- **Skill:** `has_skill` is the `random_forest` result in
  `evaluation_results.json`: overall Brier skill score above 0.
- **Tier:** follows the value the app shows. With skill, it comes from
  `probability`; without, from `historical_rate`, which is always `Normal`.
  `probability` is archived either way. The reference rate, the zero-rate
  fallback (the mean of the district rates) and the multipliers are the
  [tier rule](#calibration-and-tiers). The map tier is the row whose `target`
  is `tier_target` in `tiers.json`.

**Output:** `forecast_<year><season>_<issue_date>.csv`, for example
`forecast_2027B_2027-02-28.csv`. UTF-8 CSV, 60 rows (one per district and
target), sorted by `target` then `district`:

| Column | Meaning |
|---|---|
| `district`, `season`, `year` | the forecast's district, season and year of the rains |
| `issue_date` | `YYYY-MM-DD` |
| `target` | `moderate` or `severe` |
| `probability` | forest probability, 4 dp |
| `prob_low`, `prob_high` | 10th and 90th percentiles of per-tree probabilities, 4 dp |
| `historical_rate` | district rate over all labelled years, 4 dp |
| `has_skill` | `True` or `False` |
| `tier` | `Normal`, `Watch`, `Alert` or `Warning` |
| `model_version` | `random_forest@<git short SHA>`, plus `-dirty` with uncommitted changes under `pipeline/` or `data/processed/`; `random_forest@unknown` without git |
| `data_as_of` | last day of the latest climate month used |
| `created_at` | UTC time the file was written, `YYYY-MM-DDTHH:MM:SSZ` |

**Written once:** the file is created exclusively. If it already exists, the
command fails with exit code 1 and leaves the file unchanged. An issued
forecast is never rewritten, amended or deleted by the pipeline.

**Publishing:** the command never runs git. The
[scheduled job](#scheduled-job) commits the file to `main` as issued. After a
manual local run, a person reviews and commits it.

Training takes about a minute on the full data.

## Scheduled job

`.github/workflows/forecast.yml` issues each season's forecast on GitHub
Actions and commits it to `main`, so every forecast is archived in git as
issued.

**When:** at 06:00 UTC (08:00 in Kigali) on 31 August for Season A, and on 28
and 29 February for Season B. Whether a forecast is due is decided by:

```sh
python -m dropre_pipeline.schedule [--date YYYY-MM-DD]
```

It prints `season=<A|B>` and `year=<YYYY>` when the date is an issue date (31
August, or the last day of February) and nothing otherwise. So the 28 February
run does nothing in a leap year, and the 29 February run issues. A run with
nothing due ends successfully without changing anything.

**What it runs, in order:**

1. [Data refresh](#data-refresh) (`python -m dropre_pipeline.refresh`).
2. Commits the changed `data/processed/` files and `data/raw/` manifests as
   `data: scheduled climate data refresh`, if anything changed, and pushes.
   This comes first so the tree is clean when the forecast is issued: its
   `model_version` is then `random_forest@<sha of this data commit>`, not
   `-dirty`.
3. [Issue a forecast](#issue-a-forecast) for the due season and year.
4. Commits the new file in `data/forecasts/` as `forecast: issue <year><season>`
   and pushes.

Commits are made by `github-actions[bot]` straight to `main`. The job runs only
on `main` and never overlaps another run of itself. It never rebases: if `main`
moved during the run, the push fails, and you rerun it.

**Repository secrets** (Settings -> Secrets and variables -> Actions):
`CDS_API_URL` (`https://cds.climate.copernicus.eu/api`) and `CDS_API_KEY`. They
reach only the refresh step.

**Run by hand:** Actions -> Seasonal forecast -> Run workflow. With season
`auto` and no year, it uses today's date like the schedule. With season `A` or
`B` and a four-digit year, it refreshes and issues that season now.

**When it fails:** no forecast is committed, but the data commit may already be
pushed. Fix the cause and run it by hand. A rerun for a season that was already
issued fails, because the forecast file exists and is never overwritten.

**Known limits:**

- GitHub can delay scheduled runs. A run delayed past the issue date (UTC)
  finds nothing due; issue it by hand.
- GitHub disables scheduled workflows in a public repository after 60 days
  without activity. Re-enable it on the Actions tab before an issue date.
- CHIRPS can lag. If July's rainfall is not published by 31 August, issuing
  fails and names the missing month; run it by hand once CHIRPS publishes it.
  The same applies to January's satellite soil moisture for Season B.

## Label checks

```sh
python -m dropre_pipeline.label_checks
```

Findings are in [LABEL_CHECKS.md](LABEL_CHECKS.md). Run after `drought_labels`.

| Input | Output |
|---|---|
| `data/events/reported_drought_events.csv` (collected by hand) | `check_status` in `drought_labels_season.csv` |
| `data/processed/sas_district_yields.csv` | `data/processed/label_check_yields.csv` |

- **Events:** `district, province, season, year, source, description, url`. Fill
  exactly one of district or province. `year` is the year of the rains. Add a row
  only from a page you have read that states the season and reports drought.
- **`check_status`:** a district report gives `matches_report` if the label is
  moderate drought or worse, else `conflicts`. Province rows and missing reports
  leave `unchecked`. `drought_labels` applies the same rule, so a rerun keeps it.
- **Yields:** maize and bush beans, `anomaly = yield / median - 1` per district,
  season and crop (at least 5 years). A shortfall is `anomaly <= -0.15`.

## Vulnerability layer

```sh
python ../data/extract_sas_irrigation.py   # needs python-calamine; reads data/raw/sas/sas_2025.xlsx
python -m dropre_pipeline.vulnerability
```

How exposed each district's farming is to drought, apart from the forecast. It
is **not a model input** and never changes a probability or tier.

| Input | Source |
|---|---|
| `data/vulnerability/risk_atlas_drought_susceptibility.csv` | National Risk Atlas (2015), transcribed by hand; see [its README](../data/vulnerability/README.md) |
| `data/processed/sas_district_irrigation.csv` | 2025 Seasonal Agricultural Survey, Tables 64 and 65 |
| `data/processed/sas_district_yields.csv` | Seasonal Agricultural Survey yields, 2017-2025 |

Output `data/processed/vulnerability_district.csv`, one row per district and
season (60 rows):

- `very_high_pct` ... `very_low_pct`: share of the district's area in each atlas
  drought susceptibility class, as printed. The atlas is from 2015. All five
  are empty for Rwamagana Season B, which the atlas does not publish.
- `drought_susceptibility_share`: `(very_high_pct + high_pct) / 100`, the
  atlas's own "high or very high" grouping.
- `irrigating_farmers_share`: share of farmers who irrigated, by any
  method, traditional or modern. It is **not** the share of land irrigated.
  `irrigation_sas_year` gives the survey year.
- `main_crops`: up to three crops by mean harvested area over the survey years
  that report area, `;`-separated, largest first. Ranked by area, not value.
  Bush and climbing beans count as their `beans` total. Empty if the survey
  gives no area.
- `atlas_year`: 2015.

The loaders stop with an error naming the row if a district or season is
missing or repeated, a percentage is outside 0-100, an atlas row is partly
empty, or a filled atlas row does not sum to 95-101.

## Pinned requirements

`requirements.txt` pins the top-level packages from the project plan. Resolved on
2026-12-09 in a `python:3.12-slim` container by installing the unpinned set and
copying the installed versions:

```sh
docker run --rm python:3.12-slim sh -c "pip install -q pandas pyarrow geopandas xarray rasterio scikit-learn xgboost joblib pytest && pip freeze"
```

Add a package here, pinned the same way, in the feature that first uses it.
