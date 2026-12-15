import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import baselines as bl
from dropre_pipeline import features as ft
from dropre_pipeline import xgboost_model as xg

MODERATE = bl.TARGETS["moderate"]
SEVERE = bl.TARGETS["severe"]
TRAIN_YEARS = set(range(1990, 2005))
TEST_YEARS = set(range(2005, 2010))


@pytest.fixture(autouse=True)
def small_model(monkeypatch) -> None:
    """Fewer trees and a two-candidate grid keep the tests fast."""
    monkeypatch.setattr(xg, "N_ESTIMATORS", 20)
    monkeypatch.setattr(xg, "PARAM_GRID", {"max_depth": [1, 2], "min_child_weight": [1]})


def table(seed: int = 0, districts: tuple[str, ...] = ("Bugesera", "Kayonza", "Nyagatare"), years: range = range(1990, 2010)) -> pd.DataFrame:
    """Wide model table with random features and labels driven by low prev_season_spi."""
    rng = np.random.default_rng(seed)
    rows = [(d, s, y) for d in districts for s in ("A", "B") for y in years]
    df = pd.DataFrame(rows, columns=bl.KEYS)
    for name in ft.FEATURE_NAMES:
        df[name] = rng.normal(0, 1, size=len(df))
    noise = rng.normal(0, 0.7, size=len(df))
    df[MODERATE] = pd.array(df["prev_season_spi"] + noise < -0.5, dtype="boolean")
    df[SEVERE] = pd.array(df["prev_season_spi"] + noise < -1.0, dtype="boolean")
    return df


def probabilities(out: pd.DataFrame) -> pd.Series:
    return out.set_index(bl.KEYS + ["target"])["probability"].sort_index()


def season_a_train(df: pd.DataFrame) -> pd.DataFrame:
    return df[(df["season"] == "A") & df["year"].isin(TRAIN_YEARS)]


# ---------- tuning ----------


def test_tuning_sees_only_training_years(monkeypatch) -> None:
    seen: list[set[int]] = []
    real_fit = xg.fit_xgboost

    def recording_fit(train, label):
        seen.append(set(train["year"]))
        return real_fit(train, label)

    monkeypatch.setattr(xg, "fit_xgboost", recording_fit)
    xg.predict_xgboost(table(), TRAIN_YEARS, TEST_YEARS)
    assert len(seen) == 4  # 2 seasons x 2 targets
    assert all(years == TRAIN_YEARS for years in seen)


def test_inner_folds_are_training_year_blocks() -> None:
    search = xg.fit_xgboost(season_a_train(table()), MODERATE)
    assert search.n_splits_ == 3  # 15 training years in 5-year blocks


def test_held_out_rows_do_not_change_tuning_or_other_predictions() -> None:
    df = table()
    base = xg.predict_xgboost(df, TRAIN_YEARS, TEST_YEARS)
    base_params = xg.fit_xgboost(season_a_train(df), MODERATE).best_params_

    changed = df.copy()
    held_out = changed["year"].isin(TEST_YEARS)
    changed.loc[held_out, MODERATE] = ~changed.loc[held_out, MODERATE]
    changed.loc[held_out, SEVERE] = ~changed.loc[held_out, SEVERE]
    one_row = held_out & (changed["district"] == "Kayonza") & (changed["season"] == "A") & (changed["year"] == 2007)
    changed.loc[one_row, ft.FEATURE_NAMES] = 5.0

    out = xg.predict_xgboost(changed, TRAIN_YEARS, TEST_YEARS)
    assert xg.fit_xgboost(season_a_train(changed), MODERATE).best_params_ == base_params

    other = ~((out["district"] == "Kayonza") & (out["season"] == "A") & (out["year"] == 2007))
    pd.testing.assert_series_equal(probabilities(out[other]), probabilities(base[other]))
    assert (out.loc[other, "observed"].to_numpy() != base.loc[other, "observed"].to_numpy()).all()


# ---------- predictions ----------


def test_one_probability_per_labelled_test_row_and_target() -> None:
    df = table()
    df.loc[(df["district"] == "Bugesera") & (df["season"] == "B") & (df["year"] == 2006), MODERATE] = pd.NA
    nan_row = (df["district"] == "Nyagatare") & (df["season"] == "A") & (df["year"] == 2008)
    df.loc[nan_row, ["dmi_latest", "spi_1", "soil_l2_anomaly"]] = np.nan

    out = xg.predict_xgboost(df, TRAIN_YEARS, TEST_YEARS)
    assert list(out.columns) == bl.OUTPUT_COLUMNS
    assert set(out["model"]) == {"xgboost"}
    assert set(out["year"]) == TEST_YEARS
    n_test = int(df["year"].isin(TEST_YEARS).sum())
    assert len(out) == 2 * n_test - 1
    assert not out.duplicated(bl.KEYS + ["target"]).any()
    assert out["probability"].between(0, 1).all()
    nan_out = out[(out["district"] == "Nyagatare") & (out["season"] == "A") & (out["year"] == 2008)]
    assert len(nan_out) == 2 and nan_out["probability"].notna().all()


def test_predictions_are_deterministic() -> None:
    df = table()
    first = xg.predict_xgboost(df, TRAIN_YEARS, TEST_YEARS)
    second = xg.predict_xgboost(df, TRAIN_YEARS, TEST_YEARS)
    pd.testing.assert_frame_equal(first, second)


def test_single_class_training_labels_raise() -> None:
    df = table()
    df[SEVERE] = pd.array([False] * len(df), dtype="boolean")
    with pytest.raises(ValueError, match="single class"):
        xg.predict_xgboost(df, TRAIN_YEARS, TEST_YEARS)
