"""Repository folders the pipeline reads from and writes to."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Raw downloads: re-creatable, gitignored.
RAW_DIR = REPO_ROOT / "data" / "raw"
# Derived feature tables: re-creatable, gitignored.
FEATURES_DIR = REPO_ROOT / "data" / "features"
# Trained model binaries: gitignored.
MODELS_DIR = REPO_ROOT / "models"
# Forecasts archived exactly as issued: tracked in git.
FORECASTS_DIR = REPO_ROOT / "data" / "forecasts"

# Cross-validated evaluation results, written by evaluation.py: tracked in git.
EVALUATION_DIR = REPO_ROOT / "data" / "evaluation"
# Provisional risk-tier thresholds and drought-call rule: tracked in git.
TIERS_FILE = REPO_ROOT / "pipeline" / "tiers.json"

# District climate tables from the rainfall and ERA5-Land steps, plus drought
# labels: tracked in git.
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
# District boundaries (30 polygons; `shapeName` is the district name): tracked.
BOUNDARIES_FILE = REPO_ROOT / "data" / "boundaries" / "geoBoundaries-RWA-ADM2.geojson"
# ESA CCI satellite soil moisture per district and month, written by
# district_cci_sm.py: tracked. Its raw NetCDF files are gitignored.
CCI_SM_FILE = PROCESSED_DIR / "cci_soil_moisture_district_monthly.csv"
CCI_SM_DIR = RAW_DIR / "cci_sm" / "monthly"
# ECMWF SEAS5 forecast rain per district and season, written by
# district_seas5.py: tracked. Its raw NetCDF files are gitignored.
SEAS5_FILE = PROCESSED_DIR / "seas5_district_season.csv"
SEAS5_DIR = RAW_DIR / "seas5"
# ONI and DMI monthly series, written by climate_indices.py: tracked.
CLIMATE_INDICES_FILE = PROCESSED_DIR / "climate_indices.csv"
# Hand-collected drought reports used to check the labels: tracked.
EVENTS_FILE = REPO_ROOT / "data" / "events" / "reported_drought_events.csv"
# Drought susceptibility transcribed by hand from the 2015 National Risk Atlas: tracked.
SUSCEPTIBILITY_FILE = REPO_ROOT / "data" / "vulnerability" / "risk_atlas_drought_susceptibility.csv"
