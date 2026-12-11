import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import drought_labels as dl


def rain_table(districts: list[str], years: range) -> pd.DataFrame:
    rows = [(d, y, m, None, f"f{y}{m}", 100.0, 1.0) for d in districts for y in years for m in range(1, 13)]
    return pd.DataFrame(rows, columns=["district", "year", "month", "sub", "file", "rain_mm", "valid_fraction"])


def era5_table(districts: list[str], years: range) -> pd.DataFrame:
    rows = [(d, y, m, 20.0, 15.0, 70.0, 0.7, 0.3, 0.3, 1.0, 1.0) for d in districts for y in years for m in range(1, 13)]
    return pd.DataFrame(
        rows,
        columns=["district", "year", "month", "temp_c", "dewpoint_c", "rh_pct", "vpd_kpa",
                 "soil_m3_l1", "soil_m3_l2", "valid_fraction_air", "valid_fraction_soil"],
    )


# ---------- merge ----------


def test_merge_full_match_keeps_columns_in_order() -> None:
    merged, report = dl.merge_climate(rain_table(["A", "B"], range(2000, 2002)), era5_table(["A", "B"], range(2000, 2002)))
    assert report.matched == 48 and not report.rain_only and not report.era5_only
    assert list(merged.columns[:5]) == ["district", "year", "month", "rain_mm", "rain_valid_fraction"]
    assert "sub" not in merged.columns and "file" not in merged.columns
    assert list(merged.columns[-1:]) == ["valid_fraction_soil"]


def test_merge_reports_unmatched_rows_on_each_side() -> None:
    merged, report = dl.merge_climate(rain_table(["Gasabo"], range(2000, 2001)), era5_table(["Gasabo "], range(2000, 2001)))
    assert report.matched == 0 and len(merged) == 0
    assert report.rain_only[0] == ("Gasabo", 2000, 1)
    assert report.era5_only[0] == ("Gasabo ", 2000, 1)
    assert len(report.rain_only) == len(report.era5_only) == 12


def test_merge_rejects_dekad_rows() -> None:
    rain = rain_table(["A"], range(2000, 2001))
    rain.loc[0, "sub"] = 1
    with pytest.raises(ValueError, match="sub"):
        dl.merge_climate(rain, era5_table(["A"], range(2000, 2001)))


def test_merge_rejects_duplicate_keys() -> None:
    era5 = era5_table(["A"], range(2000, 2001))
    with pytest.raises(ValueError, match="ERA5-Land table has more than one row for A 2000-01"):
        dl.merge_climate(rain_table(["A"], range(2000, 2001)), pd.concat([era5, era5.iloc[:1]]))


# ---------- latitude and PET ----------


def write_geojson(path: Path, districts: dict[str, tuple[float, float]]) -> None:
    features = []
    for name, (south, north) in districts.items():
        ring = [[30.0, south], [30.5, south], [30.5, north], [30.0, north], [30.0, south]]
        features.append({"type": "Feature", "properties": {"shapeName": name},
                         "geometry": {"type": "Polygon", "coordinates": [ring]}})
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")


def test_district_latitudes_uses_polygon_midpoint(tmp_path: Path) -> None:
    path = tmp_path / "b.geojson"
    write_geojson(path, {"A": (-2.0, -1.0), "B": (-3.0, -2.5)})
    assert dl.district_latitudes(path) == {"A": -1.5, "B": -2.75}


def test_multipolygon_latitudes() -> None:
    coords = [[[[30, -1.0], [30, -2.0]]], [[[29, -2.5], [29, -1.2]]]]
    assert min(dl._latitudes(coords)) == -2.5 and max(dl._latitudes(coords)) == -1.0


def test_day_length_is_12_hours_at_equator() -> None:
    assert np.allclose(dl.day_length_hours(0.0, np.array([15, 105, 196, 288])), 12.0)


def test_pet_hand_worked_case() -> None:
    # Constant 20 °C at the equator: I = 12 * 4**1.514 = 97.88, a = 2.1407,
    # PET = 16 * (200 / 97.88)**2.1407 = 73.87 mm for a 30-day, 12-hour month;
    # January has 31 days, so 76.34 mm.
    years = np.repeat(2000, 12)
    months = np.arange(1, 13)
    pet = dl.thornthwaite_pet(np.full(12, 20.0), 0.0, years, months)
    assert pet[0] == pytest.approx(76.34, rel=0.01)


def test_pet_rises_with_temperature_and_is_zero_when_freezing() -> None:
    temps = np.array([-1.0, 10, 15, 18, 20, 22, 24, 25, 26, 21, 19, 17])
    pet = dl.thornthwaite_pet(temps, -2.0, np.repeat(2000, 12), np.arange(1, 13))
    assert pet[0] == 0
    hot, cool = dl.thornthwaite_pet(np.array([25.0, 15.0]), -2.0, np.array([2000, 2000]), np.array([3, 3]))
    assert hot > cool > 0


def test_add_pet_names_missing_district() -> None:
    merged, _ = dl.merge_climate(rain_table(["Kayonza"], range(2000, 2001)), era5_table(["Kayonza"], range(2000, 2001)))
    with pytest.raises(ValueError, match="Kayonza"):
        dl.add_pet(merged, {"Gasabo": -1.9})


# ---------- SPI and SPEI ----------


def test_rolling_sum_needs_all_months() -> None:
    result = dl.rolling_sum(pd.Series([1.0, 2, 3, 4]), 3)
    assert result.isna().tolist() == [True, True, False, False]
    assert result.iloc[-1] == 9


def test_spi_on_gamma_sample_is_standard_and_ordered() -> None:
    rain = np.random.default_rng(7).gamma(2.0, 50.0, size=45)
    result = dl.spi(rain)
    assert abs(result.mean()) < 0.15
    assert abs(result.std() - 1) < 0.15
    assert (np.argsort(result) == np.argsort(rain)).all()


def test_spi_handles_zero_rain() -> None:
    rain = np.random.default_rng(1).gamma(1.0, 10.0, size=30)
    rain[:5] = 0
    result = dl.spi(rain)
    assert np.isfinite(result).all()
    assert result[:5].max() < result[5:].min() + 1e-9


def test_spi_needs_ten_values() -> None:
    assert np.isnan(dl.spi(np.array([10.0] * 9 + [np.nan] * 5))).all()
    assert np.isnan(dl.spi(np.array([0.0] * 20 + [5.0] * 9))).all()


def test_spei_handles_negative_balance() -> None:
    balance = np.random.default_rng(3).normal(-20, 50, size=45)
    assert (balance < 0).any()
    result = dl.spei(balance)
    assert np.isfinite(result).all()
    assert (np.argsort(result) == np.argsort(balance)).all()
    assert abs(result.mean()) < 0.2


def test_standardized_table_leaves_first_months_empty() -> None:
    years = range(1990, 2005)
    rain = rain_table(["A"], years)
    rain["rain_mm"] = np.random.default_rng(5).gamma(2.0, 50.0, size=len(rain))
    merged, _ = dl.merge_climate(rain, era5_table(["A"], years))
    merged["pet_mm"] = 80.0
    table, failed = dl.standardized_table(merged)
    assert failed == 0
    assert table["spi_12"].iloc[:11].isna().all() and table["spi_12"].iloc[11:].notna().all()
    assert table["spi_1"].notna().all() and table["spei_3"].iloc[2:].notna().all()


@pytest.mark.parametrize("func", [dl.spi, dl.spei])
def test_fit_ignores_values_outside_reference(func) -> None:
    values = np.random.default_rng(11).gamma(2.0, 50.0, size=30)
    reference = np.ones(30, dtype=bool)
    reference[-5:] = False
    base = func(values, reference)
    changed = values.copy()
    changed[-5:] = [1.0, 900.0, 5.0, 700.0, 2.0]
    result = func(changed, reference)
    np.testing.assert_allclose(result[:-5], base[:-5])
    assert np.isfinite(result[-5:]).all()  # non-reference values still get an index


@pytest.mark.parametrize("func", [dl.spi, dl.spei])
def test_fit_default_equals_all_reference(func) -> None:
    values = np.random.default_rng(12).gamma(2.0, 50.0, size=30)
    values[3] = np.nan
    np.testing.assert_array_equal(func(values), func(values, np.ones(30, dtype=bool)))


def test_spi_needs_ten_reference_values() -> None:
    values = np.random.default_rng(13).gamma(2.0, 50.0, size=30)
    reference = np.zeros(30, dtype=bool)
    reference[:9] = True
    assert np.isnan(dl.spi(values, reference)).all()


def test_standardized_table_reference_years() -> None:
    years = range(1990, 2008)
    rain = rain_table(["A"], years)
    rain["rain_mm"] = np.random.default_rng(5).gamma(2.0, 50.0, size=len(rain))
    merged, _ = dl.merge_climate(rain, era5_table(["A"], years))
    merged["pet_mm"] = 80.0
    full, _ = dl.standardized_table(merged)
    assert full.equals(dl.standardized_table(merged, set(years))[0])

    reference = set(range(1990, 2005))
    base, failed = dl.standardized_table(merged, reference)
    assert failed == 0
    perturbed = merged.copy()
    late = perturbed["year"] >= 2006  # outside the reference years and the 12-month window of 2005
    perturbed.loc[late, "rain_mm"] *= 3
    result, _ = dl.standardized_table(perturbed, reference)
    early = result["year"] <= 2005
    pd.testing.assert_frame_equal(result[early], base[early])
    assert not result[~early].equals(base[~early])


def test_standardized_table_rejects_missing_month() -> None:
    merged, _ = dl.merge_climate(rain_table(["A"], range(2000, 2002)), era5_table(["A"], range(2000, 2002)))
    merged["pet_mm"] = 80.0
    with pytest.raises(ValueError, match="not consecutive after 2000-05"):
        dl.standardized_table(merged.drop(index=5))


# ---------- season labels ----------


def test_season_labels_pick_window_and_thresholds() -> None:
    rows = []
    for month in range(1, 13):
        row = {"district": "A", "year": 2001, "month": month}
        for kind in ("spi", "spei"):
            for n in dl.SCALES:
                row[f"{kind}_{n}"] = 0.0
        rows.append(row)
    table = pd.DataFrame(rows)
    table.loc[table["month"] == 12, ["spi_4", "spei_4"]] = [-1.0, -0.3]
    table.loc[table["month"] == 5, ["spi_3", "spei_3"]] = [-1.5, -2.0]
    table.loc[table["month"] == 12, "spi_3"] = -2.5  # wrong scale for Season A: must be ignored

    labels = dl.season_labels(table).set_index("season")
    assert labels.loc["A", "spi"] == -1.0 and labels.loc["A", "spei"] == -0.3
    assert bool(labels.loc["A", "drought_moderate_or_worse"]) and not bool(labels.loc["A", "drought_severe_or_worse"])
    assert labels.loc["B", "spi"] == -1.5
    assert bool(labels.loc["B", "drought_severe_or_worse"])
    assert (labels["check_status"] == "unchecked").all()


def test_season_labels_leave_flags_empty_without_spi() -> None:
    table = pd.DataFrame({"district": ["A"], "year": [2001], "month": [12]})
    for kind in ("spi", "spei"):
        for n in dl.SCALES:
            table[f"{kind}_{n}"] = np.nan
    labels = dl.season_labels(table)
    assert labels["drought_moderate_or_worse"].isna().all()
    assert labels["drought_severe_or_worse"].isna().all()


# ---------- command ----------


def point_main_at(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name, file in (("RAIN_FILE", "rain.csv"), ("ERA5_FILE", "era5.csv"), ("BOUNDARIES_FILE", "b.geojson"),
                       ("CLIMATE_OUT", "out/climate.csv"), ("STANDARDIZED_OUT", "out/spi.csv"),
                       ("LABELS_OUT", "out/labels.csv"), ("EVENTS_FILE", "events.csv")):
        monkeypatch.setattr(dl, name, tmp_path / file)


def test_main_writes_three_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    years = range(1990, 2002)
    rain = rain_table(["A", "B"], years)
    rain["rain_mm"] = np.random.default_rng(9).gamma(2.0, 50.0, size=len(rain))
    rain.to_csv(tmp_path / "rain.csv", index=False)
    era5_table(["A", "B"], years).to_csv(tmp_path / "era5.csv", index=False)
    write_geojson(tmp_path / "b.geojson", {"A": (-2.0, -1.0), "B": (-3.0, -2.0)})
    point_main_at(monkeypatch, tmp_path)

    assert dl.main() == 0
    climate = pd.read_csv(tmp_path / "out/climate.csv")
    spi = pd.read_csv(tmp_path / "out/spi.csv")
    labels = pd.read_csv(tmp_path / "out/labels.csv")
    assert len(climate) == len(spi) == 288 and "pet_mm" in climate.columns
    assert len(labels) == 2 * 2 * 12
    assert list(labels.columns) == ["district", "season", "year", "spi", "spei", "drought_moderate_or_worse",
                                    "drought_severe_or_worse", "check_status"]
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["climate.csv", "labels.csv", "spi.csv"]


def test_main_fails_cleanly_without_input(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    point_main_at(monkeypatch, tmp_path)
    assert dl.main() == 1
    assert "drought labels: failed" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_spei_fits_balance_skewed_toward_dry() -> None:
    # Long dry tail (negative skew): the plain log-logistic fit cannot represent it.
    balance = 200 - np.random.default_rng(11).gamma(1.5, 60.0, size=40)
    result = dl.spei(balance)
    assert np.isfinite(result).all()
    assert (np.argsort(result) == np.argsort(balance)).all()
    assert abs(result.std() - 1) < 0.2


def write_main_inputs(tmp_path: Path) -> None:
    years = range(1990, 2002)
    rain = rain_table(["Kayonza"], years)
    rain["rain_mm"] = np.random.default_rng(9).gamma(2.0, 50.0, size=len(rain))
    rain.to_csv(tmp_path / "rain.csv", index=False)
    era5_table(["Kayonza"], years).to_csv(tmp_path / "era5.csv", index=False)
    write_geojson(tmp_path / "b.geojson", {"Kayonza": (-2.0, -1.0)})


def test_main_keeps_check_status_from_events(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    write_main_inputs(tmp_path)
    (tmp_path / "events.csv").write_text(
        "district,province,season,year,source,description,url\nKayonza,,B,1995,s,d,u\n", encoding="utf-8"
    )
    point_main_at(monkeypatch, tmp_path)

    assert dl.main() == 0
    labels = pd.read_csv(tmp_path / "out/labels.csv")
    checked = labels[labels["check_status"] != "unchecked"]
    assert list(zip(checked["season"], checked["year"])) == [("B", 1995)]


def test_main_writes_nothing_for_invalid_events(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    write_main_inputs(tmp_path)
    (tmp_path / "events.csv").write_text("district\nKayonza\n", encoding="utf-8")
    point_main_at(monkeypatch, tmp_path)

    assert dl.main() == 1
    assert not (tmp_path / "out").exists()
