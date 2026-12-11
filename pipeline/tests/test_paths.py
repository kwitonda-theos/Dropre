from pathlib import Path

import pytest

from dropre_pipeline import paths


def test_repo_root_is_the_project_root() -> None:
    assert paths.REPO_ROOT.is_absolute()
    assert (paths.REPO_ROOT / "pipeline" / "dropre_pipeline").is_dir()


@pytest.mark.parametrize(
    ("folder", "relative"),
    [
        (paths.RAW_DIR, Path("data/raw")),
        (paths.FEATURES_DIR, Path("data/features")),
        (paths.MODELS_DIR, Path("models")),
        (paths.FORECASTS_DIR, Path("data/forecasts")),
    ],
)
def test_folders_sit_under_repo_root(folder: Path, relative: Path) -> None:
    assert folder.is_absolute()
    assert folder.relative_to(paths.REPO_ROOT) == relative


def test_climate_indices_file_sits_in_processed_folder() -> None:
    assert paths.CLIMATE_INDICES_FILE.parent == paths.PROCESSED_DIR
    assert paths.CLIMATE_INDICES_FILE.suffix == ".csv"


def test_processed_and_boundary_paths() -> None:
    assert paths.PROCESSED_DIR.relative_to(paths.REPO_ROOT) == Path("data/processed")
    assert paths.BOUNDARIES_FILE.relative_to(paths.REPO_ROOT) == Path(
        "data/boundaries/geoBoundaries-RWA-ADM2.geojson"
    )
    assert paths.BOUNDARIES_FILE.is_file()


def test_events_file_is_tracked_input() -> None:
    assert paths.EVENTS_FILE.relative_to(paths.REPO_ROOT) == Path("data/events/reported_drought_events.csv")
    assert paths.EVENTS_FILE.is_file()
