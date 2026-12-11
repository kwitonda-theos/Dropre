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

**Leakage warning for the models:** because the fits use all years, the monthly
SPI/SPEI values carry information from test years. That is fine for labels, but
before using them as model inputs (feature 9), refit within the training years
or show that it makes no difference.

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
