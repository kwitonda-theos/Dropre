"""Repository folders the pipeline reads from and writes to."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Raw downloads and survey tables: re-creatable, gitignored.
RAW_DIR = REPO_ROOT / "datasets"
# Derived feature tables: re-creatable, gitignored.
FEATURES_DIR = REPO_ROOT / "data" / "features"
# Trained model binaries: gitignored.
MODELS_DIR = REPO_ROOT / "models"
# Forecasts archived exactly as issued: tracked in git.
FORECASTS_DIR = REPO_ROOT / "data" / "forecasts"

# ONI and DMI monthly series, written by climate_indices.py: re-creatable.
CLIMATE_INDICES_FILE = FEATURES_DIR / "climate_indices.parquet"
