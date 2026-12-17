import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import baselines as bl
from dropre_pipeline import calibration as cal
from dropre_pipeline import features as ft
from dropre_pipeline import random_forest as rf

MODERATE = bl.TARGETS["moderate"]
SEVERE = bl.TARGETS["severe"]
TRAIN_YEARS = set(range(1990, 2005))
TEST_YEARS = set(range(2005, 2010))


@pytest.fixture(autouse=True)
def small_forest(monkeypatch) -> None:
    """Fewer trees and a two-candidate grid keep the tests fast."""
    monkeypatch.setattr(rf, "N_ESTIMATORS", 20)
    monkeypatch.setattr(rf, "PARAM_GRID", {"min_samples_leaf": [2, 10]})


def table(seed: int = 0, districts: tuple[str, ...] = ("Bugesera", "Kayonza", "Nyagatare"), years: range = range(1990, 2010)) -> pd.DataFrame:
    """Wide model table with random features and labels driven by low prev_season_spi."""
    rng = np.random.default_rng(seed)
    rows = [(d, s, y) for d in districts for s in ("A", "B") for y in years]
    df = pd.DataFrame(rows, columns=bl.KEYS)
    for name in ft.FEATURE_NAMES + ft.CANDIDATE_FEATURES:
        df[name] = rng.normal(0, 1, size=len(df))
    noise = rng.normal(0, 0.7, size=len(df))
    df[MODERATE] = pd.array(df["prev_season_spi"] + noise < -0.5, dtype="boolean")
    df[SEVERE] = pd.array(df["prev_season_spi"] + noise < -1.0, dtype="boolean")
    return df


def probabilities(out: pd.DataFrame, model: str) -> pd.Series:
    rows = out[out["model"] == model]
    return rows.set_index(bl.KEYS + ["target"])["probability"].sort_index()


def test_raw_forest_rows_match_predict_random_forest() -> None:
    df = table()
    out = cal.predict_random_forest_models(df, TRAIN_YEARS, TEST_YEARS)
    raw = rf.predict_random_forest(df, TRAIN_YEARS, TEST_YEARS)
    pd.testing.assert_frame_equal(
        out[out["model"] == rf.MODEL].reset_index(drop=True), raw.reset_index(drop=True)
    )


def test_held_out_rows_do_not_change_other_calibrated_predictions() -> None:
    df = table()
    base = cal.predict_random_forest_models(df, TRAIN_YEARS, TEST_YEARS)

    changed = df.copy()
    held_out = changed["year"].isin(TEST_YEARS)
    changed.loc[held_out, MODERATE] = ~changed.loc[held_out, MODERATE]
    changed.loc[held_out, SEVERE] = ~changed.loc[held_out, SEVERE]
    one_row = held_out & (changed["district"] == "Kayonza") & (changed["season"] == "A") & (changed["year"] == 2007)
    changed.loc[one_row, ft.FEATURE_NAMES] = 5.0
    out = cal.predict_random_forest_models(changed, TRAIN_YEARS, TEST_YEARS)

    def others(frame: pd.DataFrame) -> pd.DataFrame:
        return frame[~((frame["district"] == "Kayonza") & (frame["season"] == "A") & (frame["year"] == 2007))]

    pd.testing.assert_series_equal(probabilities(others(out), cal.MODEL), probabilities(others(base), cal.MODEL))


def test_one_row_per_labelled_test_row_target_and_model() -> None:
    df = table()
    df.loc[(df["district"] == "Bugesera") & (df["season"] == "B") & (df["year"] == 2006), MODERATE] = pd.NA
    nan_row = (df["district"] == "Nyagatare") & (df["season"] == "A") & (df["year"] == 2008)
    df.loc[nan_row, ["dmi_latest", "spi_1", "soil_l2_anomaly"]] = np.nan

    out = cal.predict_random_forest_models(df, TRAIN_YEARS, TEST_YEARS)
    assert list(out.columns) == bl.OUTPUT_COLUMNS
    assert set(out["model"]) == {rf.MODEL, cal.MODEL}
    n_test = int(df["year"].isin(TEST_YEARS).sum())
    assert len(out) == 2 * (2 * n_test - 1)
    assert not out.duplicated(bl.KEYS + ["target", "model"]).any()
    assert out["probability"].between(0, 1).all()
    nan_out = out[(out["district"] == "Nyagatare") & (out["season"] == "A") & (out["year"] == 2008)]
    assert len(nan_out) == 4 and nan_out["probability"].notna().all()


def test_predictions_are_deterministic() -> None:
    df = table()
    first = cal.predict_random_forest_models(df, TRAIN_YEARS, TEST_YEARS)
    second = cal.predict_random_forest_models(df, TRAIN_YEARS, TEST_YEARS)
    pd.testing.assert_frame_equal(first, second)


def test_single_class_training_labels_raise() -> None:
    df = table()
    df[SEVERE] = pd.array([False] * len(df), dtype="boolean")
    with pytest.raises(ValueError, match="single class"):
        cal.predict_random_forest_models(df, TRAIN_YEARS, TEST_YEARS)
    train = df[(df["season"] == "A") & df["year"].isin(TRAIN_YEARS)]
    with pytest.raises(ValueError, match="single class"):
        cal.fit_calibrated(train, SEVERE, {"min_samples_leaf": 2})
