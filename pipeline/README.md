# Dropre pipeline

Data download, drought labels, features, model training and forecast issuing.
It runs as a scheduled job and writes files; it is not a server.

| Folder | Holds | In git |
|---|---|---|
| `datasets/` | Raw downloads and survey tables (re-creatable) | No |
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
`data/features/climate_indices.parquet` (`index_name`, `month`, `value`):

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

## Pinned requirements

`requirements.txt` pins the top-level packages from the project plan. Resolved on
2026-12-09 in a `python:3.12-slim` container by installing the unpinned set and
copying the installed versions:

```sh
docker run --rm python:3.12-slim sh -c "pip install -q pandas pyarrow geopandas xarray rasterio scikit-learn xgboost joblib pytest && pip freeze"
```

Add a package here, pinned the same way, in the feature that first uses it.
