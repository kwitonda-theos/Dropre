import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import baselines as bl
from dropre_pipeline import features as ft
from dropre_pipeline import forecast as fc
from dropre_pipeline import random_forest as rf
from dropre_pipeline.reported_events import DISTRICTS
from dropre_pipeline.tiers import assign_tiers, reference_rates

DISTRICT_NAMES = sorted(DISTRICTS)
CLIMATE_YEARS = range(1990, 2014)  # ends December 2013: Season B 2014 can be issued
LABEL_YEARS = range(1990, 2014)
SETTINGS = {"tier_target": "moderate", "thresholds": {"Watch": 1.5, "Alert": 2.0, "Warning": 3.0}, "drought_call_tier": "Alert"}
MODERATE = bl.TARGETS["moderate"]
SEVERE = bl.TARGETS["severe"]


@pytest.fixture(autouse=True)
def small_forest(monkeypatch) -> None:
    """Fewer trees and a two-candidate grid keep the tests fast."""
    monkeypatch.setattr(rf, "N_ESTIMATORS", 20)
    monkeypatch.setattr(rf, "PARAM_GRID", {"min_samples_leaf": [2, 10]})


def climate_table(seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(d, y, m) for d in DISTRICT_NAMES for y in CLIMATE_YEARS for m in range(1, 13)]
    df = pd.DataFrame(rows, columns=["district", "year", "month"])
    df["rain_mm"] = rng.gamma(2.0, 50.0, size=len(df))
    df["pet_mm"] = rng.normal(80.0, 5.0, size=len(df))
    df["soil_m3_l2"] = rng.normal(0.35, 0.03, size=len(df))
    return df


def index_table(seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    months = pd.date_range("1985-01-01", "2014-12-01", freq="MS")
    frames = [
        pd.DataFrame({"index_name": name, "month": months, "value": rng.normal(0, 1, size=len(months))})
        for name in (ft.ONI, ft.DMI)
    ]
    return pd.concat(frames, ignore_index=True)


def satellite_table(seed: int = 3, years: range = range(1990, 2015)) -> pd.DataFrame:
    """CCI district table reaching January 2014, the month Season B 2014 needs."""
    rng = np.random.default_rng(seed)
    rows = [(d, y, m) for d in DISTRICT_NAMES for y in years for m in range(1, 13)]
    df = pd.DataFrame(rows, columns=["district", "year", "month"])
    df["sm_m3"] = rng.normal(0.25, 0.04, size=len(df))
    return df[(df["year"] < 2014) | (df["month"] == 1)].reset_index(drop=True)


def seasonal_table(seed: int = 4, years: range = range(1990, 2015)) -> pd.DataFrame:
    """SEAS5 district table reaching Season B 2014."""
    rng = np.random.default_rng(seed)
    rows = [(d, s, y, ft.SEAS5_START_MONTH[s]) for d in DISTRICT_NAMES for s in ("A", "B") for y in years]
    df = pd.DataFrame(rows, columns=["district", "season", "year", "start_month"])
    df["rain_mm"] = rng.normal(450.0, 80.0, size=len(df))
    df["system"] = "51"
    return df


def label_table(seed: int = 2) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(d, s, y) for d in DISTRICT_NAMES for s in ("A", "B") for y in LABEL_YEARS]
    df = pd.DataFrame(rows, columns=bl.KEYS)
    draw = rng.random(len(df))
    df[MODERATE] = pd.array(draw < 0.3, dtype="boolean")
    df[SEVERE] = pd.array(draw < 0.1, dtype="boolean")
    return df


def results(skill: dict[tuple[str, str], float | None] | None = None) -> list[dict]:
    skill = skill or {}
    return [
        {
            "model_version": "random_forest",
            "season": season,
            "target": target,
            "scope": "overall",
            "brier_skill_score": skill.get((season, target), -0.05),
        }
        for season in ("A", "B")
        for target in bl.TARGETS
    ]


@pytest.fixture(scope="module")
def inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return climate_table(), index_table(), label_table(), satellite_table(), seasonal_table()


def rows(inputs, labels=None, skill=None, season="B", year=2014) -> pd.DataFrame:
    climate, indices, default_labels, satellite, seasonal = inputs
    return fc.forecast_rows(
        climate,
        indices,
        default_labels if labels is None else labels,
        results(skill),
        SETTINGS,
        season,
        year,
        satellite,
        seasonal,
    )


@pytest.fixture(scope="module")
def no_skill(inputs) -> pd.DataFrame:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rf, "N_ESTIMATORS", 20)
        mp.setattr(rf, "PARAM_GRID", {"min_samples_leaf": [2, 10]})
        return rows(inputs)


# ---------- forecast rows ----------


def test_one_row_per_district_and_target(no_skill: pd.DataFrame) -> None:
    assert list(no_skill.columns) == fc.ROW_COLUMNS
    assert len(no_skill) == 60
    assert not no_skill.duplicated(["district", "target"]).any()
    assert set(no_skill["district"]) == DISTRICTS
    assert set(no_skill["season"]) == {"B"} and set(no_skill["year"]) == {2014}
    assert set(no_skill["issue_date"]) == {"2014-02-28"}
    assert list(no_skill["target"]) == ["moderate"] * 30 + ["severe"] * 30
    assert list(no_skill["district"]) == DISTRICT_NAMES * 2


def test_range_is_ordered_and_within_zero_and_one(no_skill: pd.DataFrame) -> None:
    for column in ("probability", "prob_low", "prob_high", "historical_rate"):
        assert no_skill[column].between(0, 1).all()
    assert (no_skill["prob_low"] <= no_skill["prob_high"]).all()
    assert (no_skill["prob_low"] < no_skill["prob_high"]).any()


def test_without_skill_the_tier_is_normal_and_probability_kept(no_skill: pd.DataFrame) -> None:
    assert not no_skill["has_skill"].any()
    assert set(no_skill["tier"]) == {"Normal"}
    assert no_skill["probability"].nunique() > 1


def test_historical_rate_is_the_district_share_of_labelled_years(inputs, no_skill: pd.DataFrame) -> None:
    labels = inputs[2]
    season = labels[labels["season"] == "B"]
    expected = season.groupby("district")[MODERATE].mean().astype(float).round(4)
    got = no_skill[no_skill["target"] == "moderate"].set_index("district")["historical_rate"]
    pd.testing.assert_series_equal(got.sort_index(), expected.sort_index(), check_names=False)


def test_with_skill_the_tier_comes_from_probability(inputs) -> None:
    out = rows(inputs, skill={("B", "moderate"): 0.1, ("B", "severe"): 0.1})
    assert out["has_skill"].all()
    labels = inputs[2]
    season_rate = out["target"].map(
        {t: labels[labels["season"] == "B"].groupby("district")[c].mean().astype(float).mean() for t, c in bl.TARGETS.items()}
    )
    reference = reference_rates(out["historical_rate"], season_rate)
    expected = assign_tiers(out["probability"], reference, SETTINGS)
    # Rounding to 4 dp can only move a ratio that sits on a multiplier; compare away from them.
    ratio = out["probability"] / reference
    clear = ~np.isclose(ratio.to_numpy()[:, None], [1.5, 2.0, 3.0], atol=1e-3).any(axis=1)
    assert (out["tier"].to_numpy()[clear] == expected[clear]).all()
    assert set(out["tier"]) - {"Normal"}


def test_zero_district_rate_uses_the_season_wide_rate(inputs) -> None:
    labels = inputs[2].copy()
    labels.loc[(labels["district"] == "Bugesera") & (labels["season"] == "B"), MODERATE] = False
    out = rows(inputs, labels=labels, skill={("B", "moderate"): 0.1})
    moderate = out[out["target"] == "moderate"].set_index("district")
    assert moderate.loc["Bugesera", "historical_rate"] == 0
    season_rate = labels[labels["season"] == "B"].groupby("district")[MODERATE].mean().astype(float).mean()
    probability = moderate.loc["Bugesera", "probability"]
    assert moderate.loc["Bugesera", "tier"] == assign_tiers([probability], [season_rate], SETTINGS)[0]


def test_two_runs_give_identical_rows(inputs, no_skill: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(rows(inputs), no_skill)


# ---------- errors ----------


def test_unknown_season_raises(inputs) -> None:
    with pytest.raises(ValueError, match="season must be one of A, B"):
        rows(inputs, season="C")


def test_missing_climate_month_raises(inputs) -> None:
    with pytest.raises(ValueError, match="needs climate data for July 2014; the climate table ends at 2013-12"):
        rows(inputs, season="A", year=2014)


def test_missing_district_raises(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    short = climate[~((climate["district"] == "Huye") & (climate["year"] == 2013))]
    with pytest.raises(ValueError, match="needs climate data for December 2013.*e.g. Huye"):
        rows((short, indices, labels, satellite, seasonal))


def test_existing_label_is_a_hindcast(inputs) -> None:
    with pytest.raises(ValueError, match="hindcast"):
        rows(inputs, season="B", year=2013)


def test_missing_skill_result_raises(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    only_a = [r for r in results() if r["season"] == "A"]
    with pytest.raises(ValueError, match="no overall result for random_forest, Season B"):
        fc.forecast_rows(climate, indices, labels, only_a, SETTINGS, "B", 2014, satellite, seasonal)


def test_single_class_training_labels_raise(inputs) -> None:
    labels = inputs[2].copy()
    labels[SEVERE] = pd.array([False] * len(labels), dtype="boolean")
    with pytest.raises(ValueError, match="single class"):
        rows(inputs, labels=labels)


# ---------- archive and command ----------


def stamped(table: pd.DataFrame) -> pd.DataFrame:
    out = table.copy()
    out["model_version"] = "random_forest@abc1234"
    out["data_as_of"] = "2013-12-31"
    out["created_at"] = "2014-02-28T06:00:00Z"
    return out


def test_data_as_of_is_the_end_of_the_latest_climate_month() -> None:
    assert fc.data_as_of("B", 2027) == pd.Timestamp("2026-12-31")
    assert fc.data_as_of("A", 2027) == pd.Timestamp("2027-07-31")


def test_write_forecast_names_and_fills_the_file(tmp_path, no_skill: pd.DataFrame) -> None:
    out_dir = tmp_path / "nested" / "forecasts"
    path = fc.write_forecast(stamped(no_skill), out_dir)
    assert path == out_dir / "forecast_2014B_2014-02-28.csv"
    back = pd.read_csv(path)
    assert list(back.columns) == fc.COLUMNS
    assert len(back) == 60
    assert set(back["model_version"]) == {"random_forest@abc1234"}
    assert set(back["has_skill"]) == {False}
    first_line = path.read_bytes().splitlines()[1].decode()
    assert first_line.startswith("Bugesera,B,2014,2014-02-28,moderate,0.")
    assert len(first_line.split(",")[5].split(".")[1]) == 4


def test_write_forecast_never_overwrites(tmp_path, no_skill: pd.DataFrame) -> None:
    path = fc.write_forecast(stamped(no_skill), tmp_path)
    before = path.read_bytes()
    changed = stamped(no_skill)
    changed["probability"] = 0.5
    with pytest.raises(FileExistsError):
        fc.write_forecast(changed, tmp_path)
    assert path.read_bytes() == before


def test_command_exit_codes(tmp_path, monkeypatch, capsys, inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    monkeypatch.setattr(fc, "load_inputs", lambda: (climate, indices, labels, results(), SETTINGS, satellite, seasonal))
    monkeypatch.setattr(fc, "git_model_version", lambda: "random_forest@abc1234")
    monkeypatch.setattr(fc, "utc_now", lambda: "2014-02-28T06:00:00Z")
    argv = ["--season", "B", "--year", "2014", "--out-dir", str(tmp_path)]

    assert fc.main(argv) == 0
    path = tmp_path / "forecast_2014B_2014-02-28.csv"
    out = capsys.readouterr().out
    assert str(path) in out and "moderate" in out and "Normal 30" in out
    back = pd.read_csv(path)
    assert set(back["data_as_of"]) == {"2013-12-31"}
    assert set(back["created_at"]) == {"2014-02-28T06:00:00Z"}
    before = path.read_bytes()

    assert fc.main(argv) == 1
    assert capsys.readouterr().err.startswith("forecast: failed: ")
    assert path.read_bytes() == before


# ---------- satellite soil moisture (kept for Season B) ----------


def test_season_b_forest_uses_satellite_soil_moisture(inputs, monkeypatch) -> None:
    columns: list[list[str]] = []
    real_fit = rf.fit_random_forest

    def recording_fit(train, label, features=None):
        columns.append(list(features))
        return real_fit(train, label, features)

    monkeypatch.setattr(rf, "fit_random_forest", recording_fit)
    rows(inputs)
    assert columns and all(c == rf.RF_FEATURES + ["cci_sm_anomaly", "seas5_rain_anomaly"] for c in columns)


def test_season_a_forest_does_not_use_it(monkeypatch) -> None:
    assert rf.rf_features("A") == rf.RF_FEATURES
    assert rf.rf_features("B") == rf.RF_FEATURES + ["cci_sm_anomaly", "seas5_rain_anomaly"]


def test_season_b_without_the_satellite_month_raises(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    short = satellite[satellite["year"] < 2014]
    with pytest.raises(ValueError, match="needs satellite soil moisture for January 2014"):
        rows((climate, indices, labels, short, seasonal))
    with pytest.raises(ValueError, match="needs satellite soil moisture"):
        rows((climate, indices, labels, None, seasonal))


def test_satellite_values_change_the_season_b_forecast(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    other = satellite.copy()
    other["sm_m3"] = satellite_table(seed=9)["sm_m3"]
    a = rows(inputs)
    b = rows((climate, indices, labels, other, seasonal))
    assert not np.allclose(a["probability"], b["probability"])


# ---------- SEAS5 seasonal forecast (kept for Season B, feature 22c) ----------


def test_season_b_without_its_seas5_forecast_raises(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    short = seasonal[~((seasonal["season"] == "B") & (seasonal["year"] == 2014))]
    with pytest.raises(ValueError, match="needs the SEAS5 forecast started in February 2014; run python -m dropre_pipeline.district_seas5"):
        rows((climate, indices, labels, satellite, short))
    one_gap = seasonal.copy()
    one_gap.loc[(one_gap["season"] == "B") & (one_gap["year"] == 2014) & (one_gap["district"] == DISTRICT_NAMES[0]), "rain_mm"] = np.nan
    with pytest.raises(ValueError, match="needs the SEAS5 forecast"):
        rows((climate, indices, labels, satellite, one_gap))
    with pytest.raises(ValueError, match="needs the SEAS5 forecast"):
        rows((climate, indices, labels, satellite, None))


def test_seas5_values_change_the_season_b_forecast(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    other = seasonal.copy()
    other["rain_mm"] = seasonal_table(seed=11)["rain_mm"]
    a = rows(inputs)
    b = rows((climate, indices, labels, satellite, other))
    assert not np.allclose(a["probability"], b["probability"])


def test_season_a_forest_does_not_read_seas5(inputs) -> None:
    climate, indices, labels, satellite, seasonal = inputs
    labels = labels[~((labels["season"] == "A") & (labels["year"] == 2013))]
    a = rows((climate, indices, labels, satellite, seasonal), season="A", year=2013)
    b = rows((climate, indices, labels, satellite, None), season="A", year=2013)
    pd.testing.assert_frame_equal(a, b)
