from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import features as ft

YEARS = range(1990, 2014)
REFERENCE = set(range(1990, 2010))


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


def wide(features: pd.DataFrame) -> pd.DataFrame:
    return features.pivot_table(
        index=["district", "season", "year"], columns="feature_name", values="value", dropna=False
    )


# ---------- dates ----------


def test_issue_dates_including_leap_year() -> None:
    assert ft.issue_date("A", 2023) == pd.Timestamp("2023-08-31")
    assert ft.issue_date("B", 2023) == pd.Timestamp("2023-02-28")
    assert ft.issue_date("B", 2024) == pd.Timestamp("2024-02-29")


def test_latest_known_month_per_source() -> None:
    issue = pd.Timestamp("2023-08-31")
    assert ft.latest_known_month(issue, ft.CLIMATE) == pd.Timestamp("2023-07-01")  # Jul 31 + 30 = Aug 30
    assert ft.latest_known_month(issue, ft.ONI) == pd.Timestamp("2023-07-01")  # Aug 31 + 15 is too late
    assert ft.latest_known_month(issue, ft.DMI) == pd.Timestamp("2023-01-01")  # Jan 31 + 193 = Aug 12
    # Season B: January is known on Mar 2 (Jan 31 + 30), after the issue date, so December is used.
    assert ft.latest_known_month(pd.Timestamp("2023-02-28"), ft.CLIMATE) == pd.Timestamp("2022-12-01")
    assert ft.latest_known_month(pd.Timestamp("2023-02-28"), ft.ONI) == pd.Timestamp("2023-01-01")


def test_latest_known_month_at_lag_boundary() -> None:
    # July value is known on exactly Aug 30 (Jul 31 + 30 days), not a day earlier.
    assert ft.latest_known_month(pd.Timestamp("2023-08-30"), ft.CLIMATE) == pd.Timestamp("2023-07-01")
    assert ft.latest_known_month(pd.Timestamp("2023-08-29"), ft.CLIMATE) == pd.Timestamp("2023-06-01")
    assert ft.known_at(pd.Timestamp("2023-07-01"), ft.CLIMATE) == pd.Timestamp("2023-08-30")


# ---------- build ----------


@pytest.fixture(scope="module")
def built() -> pd.DataFrame:
    return ft.build_features(climate_table(["A", "B"], YEARS), index_table(1985, 2013), REFERENCE)


def test_every_key_has_all_features_known_before_issue(built: pd.DataFrame) -> None:
    counts = built.groupby(["district", "season", "year"])["feature_name"].apply(sorted)
    assert all(names == sorted(ft.FEATURE_NAMES) for names in counts)
    assert (built["known_at"] <= built["issue_date"]).all()
    assert list(built.columns) == ft.COLUMNS


def test_rows_only_where_latest_climate_month_exists(built: pd.DataFrame) -> None:
    keys = built.drop_duplicates(["season", "year"])
    # Season B 1990 needs December 1989, which the table lacks; Season B 2014 needs December 2013.
    assert set(keys.loc[keys["season"] == "B", "year"]) == set(range(1991, 2015))
    assert set(keys.loc[keys["season"] == "A", "year"]) == set(range(1990, 2014))


def test_values_match_inputs(built: pd.DataFrame) -> None:
    indices = index_table(1985, 2013)
    oni = ft._index_series(indices, ft.ONI)
    dmi = ft._index_series(indices, ft.DMI)
    row = wide(built).loc[("A", "A", 2005)]
    assert row["oni_latest"] == pytest.approx(oni[pd.Timestamp("2005-07-01")])
    assert row["oni_change_3m"] == pytest.approx(oni[pd.Timestamp("2005-07-01")] - oni[pd.Timestamp("2005-04-01")])
    assert row["dmi_latest"] == pytest.approx(dmi[pd.Timestamp("2005-01-01")])


def test_previous_season_pairing(built: pd.DataFrame) -> None:
    from dropre_pipeline import drought_labels as dl

    climate = climate_table(["A", "B"], YEARS).sort_values(["district", "year", "month"], ignore_index=True)
    labels = dl.season_labels(dl.standardized_table(climate, REFERENCE)[0]).set_index(["district", "season", "year"])
    table = wide(built)
    assert table.loc[("B", "A", 2005), "prev_season_spi"] == pytest.approx(labels.loc[("B", "B", 2005), "spi"])
    assert table.loc[("B", "B", 2005), "prev_season_spei"] == pytest.approx(labels.loc[("B", "A", 2004), "spei"])
    assert np.isnan(table.loc[("B", "B", 1990), "prev_season_spi"])  # Season A 1989 is not in the data
    known = built.set_index(["district", "season", "year", "feature_name"])["known_at"]
    assert known[("B", "A", 2005, "prev_season_spi")] == pd.Timestamp("2005-06-30")
    assert known[("B", "B", 2005, "prev_season_spi")] == pd.Timestamp("2005-01-30")


def test_missing_index_month_gives_empty_value() -> None:
    indices = index_table(1985, 2013)
    indices = indices[~((indices["index_name"] == ft.ONI) & (indices["month"] == pd.Timestamp("2005-07-01")))]
    table = wide(ft.build_features(climate_table(["A"], YEARS), indices, REFERENCE))
    assert np.isnan(table.loc[("A", "A", 2005), "oni_latest"])
    assert np.isnan(table.loc[("A", "A", 2005), "oni_change_3m"])
    assert np.isfinite(table.loc[("A", "A", 2005), "dmi_latest"])


def test_missing_latest_climate_month_gives_no_rows() -> None:
    climate = climate_table(["A"], YEARS)
    climate = climate[~((climate["year"] == 2005) & (climate["month"] == 7))]
    # standardized_table needs consecutive months, so the gap must fail loudly rather than silently.
    with pytest.raises(ValueError, match="not consecutive"):
        ft.build_features(climate, index_table(1985, 2013), REFERENCE)
    # A table that simply ends before July 2013 has no Season A 2013 rows.
    short = climate_table(["A"], YEARS)
    short = short[~((short["year"] == 2013) & (short["month"] >= 7))]
    built = ft.build_features(short, index_table(1985, 2013), REFERENCE)
    assert not ((built["season"] == "A") & (built["year"] == 2013)).any()
    assert ((built["season"] == "B") & (built["year"] == 2013)).any()


def test_check_known_raises_on_late_feature(built: pd.DataFrame) -> None:
    late = built.head(1).copy()
    late["known_at"] = late["issue_date"] + pd.Timedelta(days=1)
    with pytest.raises(ValueError, match="after the issue date"):
        ft.check_known(late)


# ---------- leakage ----------


def test_data_after_known_months_does_not_change_row() -> None:
    climate = climate_table(["A"], YEARS)
    indices = index_table(1985, 2013)
    base = wide(ft.build_features(climate, indices, REFERENCE)).loc[("A", "A", 2011)]

    climate = climate.copy()
    after = (climate["year"] > 2011) | ((climate["year"] == 2011) & (climate["month"] > 7))
    climate.loc[after, ["rain_mm", "pet_mm", "soil_m3_l2"]] *= [3.0, 0.5, 1.5]
    indices = indices.copy()
    late_oni = (indices["index_name"] == ft.ONI) & (indices["month"] > pd.Timestamp("2011-07-01"))
    late_dmi = (indices["index_name"] == ft.DMI) & (indices["month"] > pd.Timestamp("2011-01-01"))
    indices.loc[late_oni | late_dmi, "value"] += 5.0

    result = wide(ft.build_features(climate, indices, REFERENCE)).loc[("A", "A", 2011)]
    pd.testing.assert_series_equal(result, base)


def test_non_reference_year_changes_only_rows_that_use_it() -> None:
    climate = climate_table(["A"], YEARS)
    indices = index_table(1985, 2013)
    base = wide(ft.build_features(climate, indices, REFERENCE))

    climate = climate.copy()
    climate.loc[climate["year"] == 2012, ["rain_mm", "soil_m3_l2"]] *= [3.0, 1.5]
    result = wide(ft.build_features(climate, indices, REFERENCE))

    # Rows before 2012 use no 2012 data; 2012 is outside the reference years, so fits are unchanged.
    early = result.index.get_level_values("year") < 2012
    pd.testing.assert_frame_equal(result[early], base[early])
    assert not result.loc[("A", "A", 2012)].equals(base.loc[("A", "A", 2012)])


def test_soil_anomaly_uses_reference_years_only() -> None:
    climate = climate_table(["A"], YEARS)
    base = ft.soil_anomaly(climate, REFERENCE)
    changed = climate.copy()
    changed.loc[changed["year"] >= 2010, "soil_m3_l2"] += 1.0
    result = ft.soil_anomaly(changed, REFERENCE)
    early = climate["year"] < 2010
    pd.testing.assert_series_equal(result[early], base[early])


# ---------- command ----------


def test_main_writes_csv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    climate_file, indices_file = tmp_path / "climate.csv", tmp_path / "indices.csv"
    climate_table(["A"], YEARS).to_csv(climate_file, index=False)
    index_table(1985, 2013).to_csv(indices_file, index=False, date_format="%Y-%m-%d")
    out = tmp_path / "features" / "features_season.csv"
    monkeypatch.setattr(ft, "CLIMATE_OUT", climate_file)
    monkeypatch.setattr(ft, "CLIMATE_INDICES_FILE", indices_file)
    monkeypatch.setattr(ft, "FEATURES_OUT", out)
    monkeypatch.setattr(ft, "CCI_SM_FILE", tmp_path / "no_cci.csv")
    monkeypatch.setattr(ft, "SEAS5_FILE", tmp_path / "no_seas5.csv")
    assert ft.main() == 0
    written = pd.read_csv(out)
    assert list(written.columns) == ft.COLUMNS
    assert written["issue_date"].iloc[0] == "1990-08-31"
    assert (written["known_at"] <= written["issue_date"]).all()


def test_main_fails_cleanly_without_input(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(ft, "CLIMATE_OUT", tmp_path / "missing.csv")
    monkeypatch.setattr(ft, "CCI_SM_FILE", tmp_path / "no_cci.csv")
    monkeypatch.setattr(ft, "SEAS5_FILE", tmp_path / "no_seas5.csv")
    monkeypatch.setattr(ft, "FEATURES_OUT", tmp_path / "out.csv")
    assert ft.main() == 1
    assert "features: failed" in capsys.readouterr().err
    assert not (tmp_path / "out.csv").exists()


# ---------- satellite soil moisture (candidate input) ----------


def satellite_table(districts: list[str], years: range, seed: int = 2) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(d, y, m) for d in districts for y in years for m in range(1, 13)]
    df = pd.DataFrame(rows, columns=["district", "year", "month"])
    df["sm_m3"] = rng.normal(0.25, 0.04, size=len(df))
    return df


def test_cci_lag_uses_july_for_a_and_january_for_b() -> None:
    assert ft.latest_known_month(pd.Timestamp("2023-08-31"), ft.CCI_SM) == pd.Timestamp("2023-07-01")
    # Jan 31 + 17 days = Feb 17, before the Season B issue date.
    assert ft.latest_known_month(pd.Timestamp("2023-02-28"), ft.CCI_SM) == pd.Timestamp("2023-01-01")
    assert ft.known_at(pd.Timestamp("2023-01-01"), ft.CCI_SM) == pd.Timestamp("2023-02-17")


def test_no_satellite_table_gives_no_candidate_rows(built: pd.DataFrame) -> None:
    assert not built["feature_name"].isin(ft.CANDIDATE_FEATURES).any()


def test_satellite_feature_matches_its_anomaly_and_leaves_others_unchanged(built: pd.DataFrame) -> None:
    climate, satellite = climate_table(["A", "B"], YEARS), satellite_table(["A", "B"], YEARS)
    with_sat = ft.build_features(climate, index_table(1985, 2013), REFERENCE, satellite)
    ft.check_known(with_sat)
    others = with_sat[~with_sat["feature_name"].isin(ft.CANDIDATE_FEATURES)].reset_index(drop=True)
    pd.testing.assert_frame_equal(others, built)
    candidate = with_sat[with_sat["feature_name"] == "cci_sm_anomaly"].set_index(["district", "season", "year"])
    assert len(candidate) == len(built.drop_duplicates(["district", "season", "year"]))
    anomaly = ft.soil_anomaly(satellite, REFERENCE, column="sm_m3")
    expected = anomaly[(satellite["district"] == "B") & (satellite["year"] == 2005) & (satellite["month"] == 1)]
    assert candidate.loc[("B", "B", 2005), "value"] == pytest.approx(expected.iloc[0])
    assert candidate.loc[("B", "B", 2005), "known_at"] == pd.Timestamp("2005-02-17")
    expected = anomaly[(satellite["district"] == "A") & (satellite["year"] == 2005) & (satellite["month"] == 7)]
    assert candidate.loc[("A", "A", 2005), "value"] == pytest.approx(expected.iloc[0])


def test_satellite_anomaly_uses_reference_years_only() -> None:
    climate, satellite = climate_table(["A"], YEARS), satellite_table(["A"], YEARS)
    changed = satellite.copy()
    changed.loc[changed["year"] >= 2010, "sm_m3"] += 1.0
    base = ft.build_features(climate, index_table(1985, 2013), REFERENCE, satellite)
    result = ft.build_features(climate, index_table(1985, 2013), REFERENCE, changed)
    early = base["year"] < 2010
    pd.testing.assert_frame_equal(result[early], base[early])


def test_missing_satellite_month_gives_empty_value() -> None:
    climate, satellite = climate_table(["A"], YEARS), satellite_table(["A"], YEARS)
    satellite.loc[(satellite["year"] == 2005) & (satellite["month"] == 7), "sm_m3"] = np.nan
    satellite = satellite[~((satellite["year"] == 2006) & (satellite["month"] == 7))]
    features = wide(ft.build_features(climate, index_table(1985, 2013), REFERENCE, satellite))
    assert np.isnan(features.loc[("A", "A", 2005), "cci_sm_anomaly"])
    assert np.isnan(features.loc[("A", "A", 2006), "cci_sm_anomaly"])
    assert np.isfinite(features.loc[("A", "A", 2007), "cci_sm_anomaly"])


def test_main_adds_candidate_when_satellite_file_exists(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    climate_file, indices_file, cci_file = tmp_path / "climate.csv", tmp_path / "indices.csv", tmp_path / "cci.csv"
    climate_table(["A"], YEARS).to_csv(climate_file, index=False)
    index_table(1985, 2013).to_csv(indices_file, index=False, date_format="%Y-%m-%d")
    satellite_table(["A"], YEARS).to_csv(cci_file, index=False)
    out = tmp_path / "features_season.csv"
    monkeypatch.setattr(ft, "CLIMATE_OUT", climate_file)
    monkeypatch.setattr(ft, "CLIMATE_INDICES_FILE", indices_file)
    monkeypatch.setattr(ft, "CCI_SM_FILE", cci_file)
    monkeypatch.setattr(ft, "SEAS5_FILE", tmp_path / "no_seas5.csv")
    monkeypatch.setattr(ft, "FEATURES_OUT", out)
    assert ft.main() == 0
    written = pd.read_csv(out)
    assert "cci_sm_anomaly" in set(written["feature_name"])
    assert (written["known_at"] <= written["issue_date"]).all()


# ---------- seasonal forecast candidate ----------


def seasonal_table(districts: list[str], years: range, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(d, s, y, ft.SEAS5_START_MONTH[s]) for d in districts for s in ("A", "B") for y in years]
    df = pd.DataFrame(rows, columns=["district", "season", "year", "start_month"])
    df["rain_mm"] = rng.normal(400.0, 60.0, size=len(df))
    df["system"] = "51"
    return df


def test_forecast_known_at_counts_from_the_start_month() -> None:
    assert ft.forecast_known_at(pd.Timestamp("2023-08-01")) == pd.Timestamp("2023-08-14")
    assert ft.forecast_known_at(pd.Timestamp("2024-02-01")) == pd.Timestamp("2024-02-14")


def test_seasonal_candidate_uses_the_season_start_and_release_date() -> None:
    climate = climate_table(["A"], YEARS)
    seasonal = seasonal_table(["A"], YEARS)
    features = ft.build_features(climate, index_table(1985, 2013), REFERENCE, seasonal=seasonal)
    rows = features[features["feature_name"] == "seas5_rain_anomaly"].set_index(["season", "year"])
    assert rows.loc[("A", 2005), "known_at"] == pd.Timestamp("2005-08-14")  # August start
    assert rows.loc[("B", 2005), "known_at"] == pd.Timestamp("2005-02-14")  # February start
    assert (features["known_at"] <= features["issue_date"]).all()
    # Season A 2005 uses that year's A forecast and no other row.
    reference = seasonal[(seasonal["season"] == "A") & seasonal["year"].isin(REFERENCE)]["rain_mm"]
    value = seasonal.set_index(["season", "year"]).loc[("A", 2005), "rain_mm"]
    expected = (value - reference.mean()) / reference.std()
    assert rows.loc[("A", 2005), "value"] == pytest.approx(expected)


def test_seasonal_anomaly_uses_only_reference_years() -> None:
    seasonal = seasonal_table(["A"], YEARS)
    base = ft.seasonal_anomaly(seasonal, REFERENCE)
    changed = seasonal.copy()
    changed.loc[changed["year"] >= 2010, "rain_mm"] += 500.0
    result = ft.seasonal_anomaly(changed, REFERENCE)
    early = (seasonal["year"] < 2010).to_numpy()
    np.testing.assert_allclose(result.to_numpy()[early], base.to_numpy()[early])


def test_seasonal_forecast_released_after_issue_is_nan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(ft.LAG_DAYS, ft.SEAS5, 40)  # released after the end of the start month
    features = ft.build_features(
        climate_table(["A"], YEARS), index_table(1985, 2013), REFERENCE, seasonal=seasonal_table(["A"], YEARS)
    )
    rows = features[features["feature_name"] == "seas5_rain_anomaly"]
    assert len(rows) > 0 and rows["value"].isna().all()
    assert (rows["known_at"] <= rows["issue_date"]).all()


def test_missing_seasonal_forecast_is_nan() -> None:
    seasonal = seasonal_table(["A"], YEARS)
    seasonal = seasonal[~((seasonal["season"] == "B") & (seasonal["year"] == 2006))]
    features = wide(ft.build_features(climate_table(["A"], YEARS), index_table(1985, 2013), REFERENCE, seasonal=seasonal))
    assert np.isnan(features.loc[("A", "B", 2006), "seas5_rain_anomaly"])
    assert np.isfinite(features.loc[("A", "B", 2007), "seas5_rain_anomaly"])


def test_without_seasonal_table_no_candidate_rows_and_other_features_unchanged() -> None:
    climate, indices = climate_table(["A", "B"], YEARS), index_table(1985, 2013)
    satellite = satellite_table(["A", "B"], YEARS)
    without = ft.build_features(climate, indices, REFERENCE, satellite)
    assert "seas5_rain_anomaly" not in set(without["feature_name"])
    with_table = ft.build_features(climate, indices, REFERENCE, satellite, seasonal_table(["A", "B"], YEARS))
    others = with_table[with_table["feature_name"] != "seas5_rain_anomaly"].reset_index(drop=True)
    pd.testing.assert_frame_equal(others, without)
    assert "cci_sm_anomaly" in set(others["feature_name"])


def test_main_adds_seasonal_candidate_when_its_file_exists(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys) -> None:
    climate_file, indices_file, seas5_file = tmp_path / "climate.csv", tmp_path / "indices.csv", tmp_path / "seas5.csv"
    climate_table(["A"], YEARS).to_csv(climate_file, index=False)
    index_table(1985, 2013).to_csv(indices_file, index=False, date_format="%Y-%m-%d")
    seasonal_table(["A"], YEARS).to_csv(seas5_file, index=False)
    out = tmp_path / "features_season.csv"
    monkeypatch.setattr(ft, "CLIMATE_OUT", climate_file)
    monkeypatch.setattr(ft, "CLIMATE_INDICES_FILE", indices_file)
    monkeypatch.setattr(ft, "CCI_SM_FILE", tmp_path / "no_cci.csv")
    monkeypatch.setattr(ft, "SEAS5_FILE", seas5_file)
    monkeypatch.setattr(ft, "FEATURES_OUT", out)
    assert ft.main() == 0
    written = pd.read_csv(out)
    assert "seas5_rain_anomaly" in set(written["feature_name"])
    assert "cci_sm_anomaly" not in set(written["feature_name"])
    printed = capsys.readouterr().out
    assert "seas5_rain_anomaly" in printed and "cci_sm_anomaly" not in printed
