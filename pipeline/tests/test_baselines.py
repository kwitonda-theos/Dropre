import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import baselines as bl
from dropre_pipeline import features as ft

MODERATE = bl.TARGETS["moderate"]
SEVERE = bl.TARGETS["severe"]


def table(seed: int = 0, districts: tuple[str, ...] = ("Bugesera", "Kayonza"), years: range = range(1990, 2010)) -> pd.DataFrame:
    """Wide model table with random features and labels driven by low prev_season_spi."""
    rng = np.random.default_rng(seed)
    rows = [(d, s, y) for d in districts for s in ("A", "B") for y in years]
    df = pd.DataFrame(rows, columns=bl.KEYS)
    for name in ft.FEATURE_NAMES:
        df[name] = rng.normal(0, 1, size=len(df))
    noise = rng.normal(0, 0.7, size=len(df))
    df[MODERATE] = pd.array(df["prev_season_spi"] + noise < -0.8, dtype="boolean")
    df[SEVERE] = pd.array(df["prev_season_spi"] + noise < -1.2, dtype="boolean")
    return df


def predictions_for(df: pd.DataFrame, baseline: str, target: str = "moderate", season: str | None = None) -> pd.Series:
    out = bl.predict_baselines(df, set(range(1990, 2005)), set(range(2005, 2010)))
    out = out[(out["baseline"] == baseline) & (out["target"] == target)]
    if season is not None:
        out = out[out["season"] == season]
    return out.set_index(bl.KEYS)["probability"]


# ---------- inputs ----------


def test_model_table_keeps_keys_features_and_nan() -> None:
    features = pd.DataFrame(
        [
            ("Bugesera", "A", 2000, name, np.nan if name == "dmi_latest" else 1.0)
            for name in ft.FEATURE_NAMES
        ]
        + [("Kayonza", "A", 2000, name, 2.0) for name in ft.FEATURE_NAMES],
        columns=["district", "season", "year", "feature_name", "value"],
    )
    labels = pd.DataFrame(
        {
            "district": ["Bugesera", "Kayonza", "Nyagatare"],
            "season": ["A", "A", "A"],
            "year": [2000, 2000, 2000],
            MODERATE: pd.array([True, pd.NA, False], dtype="boolean"),
            SEVERE: pd.array([False, pd.NA, False], dtype="boolean"),
        }
    )
    out = bl.model_table(features, labels)
    assert list(out["district"]) == ["Bugesera", "Kayonza"]
    assert set(ft.FEATURE_NAMES) <= set(out.columns)
    assert np.isnan(out.loc[0, "dmi_latest"])
    assert out.loc[0, "spi_1"] == 1.0
    assert pd.isna(out.loc[1, MODERATE])


def test_read_labels_keeps_empty_flags(tmp_path) -> None:
    path = tmp_path / "labels.csv"
    path.write_text(
        "district,season,year,spi,spei,drought_moderate_or_worse,drought_severe_or_worse,check_status\n"
        "Bugesera,A,1981,-1.2,,True,False,unchecked\n"
        "Bugesera,B,1981,,,,,unchecked\n"
    )
    labels = bl.read_labels(path)
    assert labels[MODERATE].tolist()[0] is True
    assert pd.isna(labels[MODERATE].iloc[1])


# ---------- historical rate ----------


def test_historical_rate_is_training_frequency_per_district_and_season() -> None:
    train = pd.DataFrame(
        {
            "district": ["X", "X", "X", "X", "Y", "Y"],
            "season": ["A", "A", "A", "B", "A", "A"],
            "year": [1, 2, 3, 1, 1, 2],
            MODERATE: pd.array([True, False, pd.NA, True, False, False], dtype="boolean"),
        }
    )
    test = pd.DataFrame({"district": ["X", "X", "Y"], "season": ["A", "B", "A"], "year": [9, 9, 9]})
    assert bl.historical_rate(train, test, MODERATE).tolist() == [0.5, 1.0, 0.0]


def test_historical_rate_ignores_test_year_labels() -> None:
    df = table()
    before = predictions_for(df, "historical_rate")
    df.loc[df["year"] >= 2005, MODERATE] = True
    after = predictions_for(df, "historical_rate")
    pd.testing.assert_series_equal(before, after)


# ---------- persistence and logistic ----------


@pytest.mark.parametrize("baseline", bl.BASELINES)
@pytest.mark.parametrize("target", bl.TARGETS)
def test_probabilities_in_unit_interval(baseline: str, target: str) -> None:
    probs = predictions_for(table(), baseline, target)
    assert len(probs) == 2 * 2 * 5
    assert ((probs >= 0) & (probs <= 1)).all()


def test_missing_inputs_still_get_a_probability() -> None:
    df = table()
    df.loc[df["year"] == 2007, bl.LOGISTIC_FEATURES] = np.nan
    df.loc[df["year"] == 1991, "prev_season_spi"] = np.nan
    for baseline in ("persistence", "logistic"):
        assert predictions_for(df, baseline).notna().all()


def test_persistence_gives_drier_input_a_higher_probability() -> None:
    train = table(years=range(1990, 2030))
    test = train.iloc[:2].copy()
    test["prev_season_spi"] = [-2.0, 2.0]
    probs = bl.logistic(train[train["season"] == "A"], test, MODERATE, bl.PERSISTENCE_FEATURES)
    assert probs[0] > probs[1]


@pytest.mark.parametrize("baseline", ["persistence", "logistic"])
def test_test_year_labels_do_not_change_predictions(baseline: str) -> None:
    df = table()
    before = predictions_for(df, baseline)
    df.loc[df["year"] >= 2005, [MODERATE, SEVERE]] = True
    pd.testing.assert_series_equal(before, predictions_for(df, baseline))


@pytest.mark.parametrize("baseline", bl.BASELINES)
def test_seasons_are_fitted_independently(baseline: str) -> None:
    df = table()
    before = predictions_for(df, baseline, season="A")
    b_rows = df["season"] == "B"
    df.loc[b_rows, ft.FEATURE_NAMES] = df.loc[b_rows, ft.FEATURE_NAMES] * 3 + 1
    df.loc[b_rows, MODERATE] = ~df.loc[b_rows, MODERATE]
    pd.testing.assert_series_equal(before, predictions_for(df, baseline, season="A"))


def test_logistic_reads_only_its_features() -> None:
    df = table()
    before = predictions_for(df, "logistic")
    df["spei_3"] = 100.0
    df["prev_season_spei"] = -100.0
    pd.testing.assert_series_equal(before, predictions_for(df, "logistic"))


def test_single_class_training_labels_raise() -> None:
    df = table()
    df[MODERATE] = pd.array([False] * len(df), dtype="boolean")
    with pytest.raises(ValueError, match="single class"):
        bl.predict_baselines(df, set(range(1990, 2005)), {2005})


def test_test_rows_with_empty_label_are_left_out() -> None:
    df = table()
    df.loc[(df["year"] == 2006) & (df["season"] == "A"), MODERATE] = pd.NA
    out = bl.predict_baselines(df, set(range(1990, 2005)), {2006})
    moderate_a = out[(out["target"] == "moderate") & (out["season"] == "A")]
    assert moderate_a.empty
    assert len(out[(out["target"] == "severe") & (out["season"] == "A")]) == 2 * 3


# ---------- leave one year out ----------


def climate_table(districts: list[str], years: range, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(d, y, m) for d in districts for y in years for m in range(1, 13)]
    df = pd.DataFrame(rows, columns=["district", "year", "month"])
    df["rain_mm"] = rng.gamma(2.0, 50.0, size=len(df))
    df["pet_mm"] = rng.normal(80.0, 5.0, size=len(df))
    df["soil_m3_l2"] = rng.normal(0.35, 0.03, size=len(df))
    return df


def index_table(first: int, last: int, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    months = pd.date_range(f"{first}-01-01", f"{last}-12-01", freq="MS")
    frames = [
        pd.DataFrame({"index_name": name, "month": months, "value": rng.normal(0, 1, size=len(months))})
        for name in (ft.ONI, ft.DMI)
    ]
    return pd.concat(frames, ignore_index=True)


def test_leave_one_year_out_predicts_every_labelled_row_from_other_years(monkeypatch) -> None:
    districts = ["Bugesera", "Kayonza"]
    years = range(1990, 2004)
    climate = climate_table(districts, years)
    indices = index_table(1989, 2004)
    labelled_years = range(1991, 2004)
    rng = np.random.default_rng(3)
    labels = pd.DataFrame(
        [(d, s, y) for d in districts for s in ("A", "B") for y in labelled_years], columns=bl.KEYS
    )
    labels[MODERATE] = pd.array(rng.random(len(labels)) < 0.4, dtype="boolean")
    labels[SEVERE] = pd.array(rng.random(len(labels)) < 0.3, dtype="boolean")

    calls: list[set[int]] = []
    real_build = bl.build_features

    def recording_build(climate, indices, reference_years):
        calls.append(set(reference_years))
        return real_build(climate, indices, reference_years)

    monkeypatch.setattr(bl, "build_features", recording_build)
    out = bl.leave_one_year_out(climate, indices, labels)

    assert calls == [set(labelled_years) - {y} for y in labelled_years]
    assert len(out) == len(labels) * len(bl.TARGETS) * len(bl.BASELINES)
    assert not out.duplicated(bl.KEYS + ["target", "baseline"]).any()
    assert out["probability"].between(0, 1).all()

    # The held-out year's prediction equals a fit on features built without that year.
    year = 1995
    train_years = set(labelled_years) - {year}
    table_ = bl.model_table(real_build(climate, indices, train_years), labels)
    expected = bl.predict_baselines(table_, train_years, {year})
    got = out[out["year"] == year]
    key = bl.KEYS + ["target", "baseline"]
    pd.testing.assert_frame_equal(
        got.sort_values(key, ignore_index=True), expected.sort_values(key, ignore_index=True)
    )


def test_brier_summary() -> None:
    predictions = pd.DataFrame(
        {
            "season": ["A", "A"],
            "target": ["moderate", "moderate"],
            "baseline": ["logistic", "logistic"],
            "probability": [0.2, 0.6],
            "observed": [0, 1],
        }
    )
    summary = bl.brier_summary(predictions)
    assert summary.loc[0, "mean"] == pytest.approx((0.04 + 0.16) / 2)
    assert summary.loc[0, "count"] == 2
