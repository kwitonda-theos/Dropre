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

## Pinned requirements

`requirements.txt` pins the top-level packages from the project plan. Resolved on
2026-12-09 in a `python:3.12-slim` container by installing the unpinned set and
copying the installed versions:

```sh
docker run --rm python:3.12-slim sh -c "pip install -q pandas pyarrow geopandas xarray rasterio scikit-learn xgboost joblib pytest && pip freeze"
```

Add a package here, pinned the same way, in the feature that first uses it.
