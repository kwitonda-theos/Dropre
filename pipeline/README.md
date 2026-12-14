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
- **Reference years:** SPI/SPEI fits and the soil anomaly use only the reference
  years passed to `build_features()`. The command uses all years, so the file is
  for inspection and final training. Evaluation must call
  `build_features(climate, indices, reference_years=train_years)` for each fold.
- Rows exist only where the climate table holds the latest known month. With
  climate data to December 2025, the last rows are Season A 2025 and Season B
  2026 (no label yet).

## Baselines

```sh
python -m dropre_pipeline.baselines
```

Reads `data/processed/climate_district_monthly.csv`,
`data/processed/climate_indices.csv` and `data/processed/drought_labels_season.csv`,
and writes `data/features/baseline_predictions_loyo.csv` (gitignored; each run
rewrites it). It takes about two minutes.

Three reference forecasts that later models must beat, each for two targets,
`moderate` (`drought_moderate_or_worse`) and `severe` (`drought_severe_or_worse`):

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

**Leave one year out:** for each labelled year, features are rebuilt with
`build_features(..., reference_years=other years)`, every baseline is fitted on
the other years, and the held-out year is predicted. The output has one row per
`district, season, year, target, baseline` with `probability` (out-of-sample) and
`observed` (0/1). A (district, season, year) needs both a label and a feature row,
so Season B 1981 is absent (its latest known climate month, December 1980,
predates the data). The command prints the mean Brier score per season, target
and baseline; skill scores and reliability belong to the testing framework.

**Known limitation:** the labels come from `drought_labels_season.csv`, whose SPI
is fitted on all years, so a held-out year's label threshold includes that year.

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

## Pinned requirements

`requirements.txt` pins the top-level packages from the project plan. Resolved on
2026-12-09 in a `python:3.12-slim` container by installing the unpinned set and
copying the installed versions:

```sh
docker run --rm python:3.12-slim sh -c "pip install -q pandas pyarrow geopandas xarray rasterio scikit-learn xgboost joblib pytest && pip freeze"
```

Add a package here, pinned the same way, in the feature that first uses it.
