from pathlib import Path

import pytest

from dropre_pipeline import paths


def test_repo_root_is_the_project_root() -> None:
    assert paths.REPO_ROOT.is_absolute()
    assert (paths.REPO_ROOT / "pipeline" / "dropre_pipeline").is_dir()


@pytest.mark.parametrize(
    ("folder", "relative"),
    [
        (paths.RAW_DIR, Path("datasets")),
        (paths.FEATURES_DIR, Path("data/features")),
        (paths.MODELS_DIR, Path("models")),
        (paths.FORECASTS_DIR, Path("data/forecasts")),
    ],
)
def test_folders_sit_under_repo_root(folder: Path, relative: Path) -> None:
    assert folder.is_absolute()
    assert folder.relative_to(paths.REPO_ROOT) == relative
