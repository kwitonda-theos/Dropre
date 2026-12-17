import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import district_seas5 as s5

DAY = 86400


def test_rate_to_mm_uses_the_month_length() -> None:
    rate = 1e-8  # m/s
    assert s5.rate_to_mm(rate, 2023, 1) == pytest.approx(rate * 31 * DAY * 1000)
    assert s5.rate_to_mm(rate, 2023, 4) == pytest.approx(rate * 30 * DAY * 1000)
    assert s5.rate_to_mm(rate, 2023, 2) == pytest.approx(rate * 28 * DAY * 1000)
    assert s5.rate_to_mm(rate, 2024, 2) == pytest.approx(rate * 29 * DAY * 1000)  # 29 February


def test_rain_and_lead_months_per_season() -> None:
    assert s5.rain_months("A") == [9, 10, 11, 12]
    assert s5.lead_months("A") == [2, 3, 4, 5]  # August start: lead 1 is August
    assert s5.rain_months("B") == [3, 4, 5]
    assert s5.lead_months("B") == [2, 3, 4]  # February start


def test_season_total_sums_the_rain_months() -> None:
    grid = np.full((2, 2), 1e-8)
    rates = {lead: grid * lead for lead in range(1, 7)}
    total = s5.season_total_mm(rates, "B", 2024)
    expected = 1e-8 * 1000 * DAY * (2 * 31 + 3 * 30 + 4 * 31)  # March, April, May
    np.testing.assert_allclose(total, np.full((2, 2), expected))
    total_a = s5.season_total_mm(rates, "A", 2023)
    expected_a = 1e-8 * 1000 * DAY * (2 * 30 + 3 * 31 + 4 * 30 + 5 * 31)  # September to December
    np.testing.assert_allclose(total_a, np.full((2, 2), expected_a))
    with pytest.raises(ValueError, match="lead months"):
        s5.season_total_mm({2: grid, 3: grid}, "B", 2024)


def test_district_rows_average_with_cell_weights() -> None:
    weights = np.zeros((2, 2, 2))
    weights[0] = [[1, 1], [0, 0]]
    weights[1] = [[0, 0.25], [0, 0.75]]
    total = np.array([[100.0, 200.0], [300.0, 400.0]])
    rows = s5.district_rows(total, weights, ["a", "b"], "A", 2020)
    assert list(rows.columns) == s5.COLUMNS
    assert rows["rain_mm"].tolist() == pytest.approx([150.0, 350.0])
    assert (rows["start_month"] == 8).all() and (rows["system"] == s5.SYSTEM).all()


def test_check_weights_requires_every_district() -> None:
    weights = np.zeros((2, 2, 2))
    weights[0, 0, 0] = 1
    weights[1, 0, 0] = 0.5
    weights[1, 0, 1] = 0.5
    assert s5.check_weights(["a", "b"], weights) == 2
    weights[1] = 0
    with pytest.raises(ValueError, match="covers b"):
        s5.check_weights(["a", "b"], weights)


def test_request_fields() -> None:
    assert s5.seas5_request("A", [1982, 1981]) == {
        "originating_centre": "ecmwf",
        "system": "51",
        "variable": ["total_precipitation"],
        "product_type": ["monthly_mean"],
        "year": ["1981", "1982"],
        "month": ["08"],
        "leadtime_month": ["2", "3", "4", "5"],
        "data_format": "netcdf",
        "area": [0, 28, -4, 32],
    }
    assert s5.seas5_request("B", [2020])["month"] == ["02"]
    assert s5.seas5_request("B", [2020])["leadtime_month"] == ["2", "3", "4"]


def test_wanted_pairs_follow_the_release_date() -> None:
    before = s5.wanted_pairs(pd.Timestamp("2026-08-13"))
    after = s5.wanted_pairs(pd.Timestamp("2026-08-14"))
    assert ("A", 2026) not in before and ("A", 2026) in after
    assert ("B", 2026) in before and ("A", 1981) in before and ("B", 1981) in before
    assert min(y for _, y in after) == 1981


def test_request_batches_split_by_season_and_block() -> None:
    pairs = [("A", y) for y in range(1981, 2003)] + [("B", 2026)]
    batches = s5.request_batches(pairs)
    assert batches[0] == ("A", list(range(1981, 1991)))
    assert batches[-1] == ("B", [2026])
    assert sum(len(years) for _, years in batches) == len(pairs)


class FakeClient:
    def __init__(self, payload: bytes = b"netcdf", zipped: bool = False):
        self.payload, self.zipped, self.requests = payload, zipped, []

    def retrieve(self, dataset: str, request: dict, target: str) -> None:
        self.requests.append((dataset, request))
        if self.zipped:
            with zipfile.ZipFile(target, "w") as bundle:
                bundle.writestr("data.nc", self.payload)
        else:
            Path(target).write_bytes(self.payload)


def test_fetch_writes_file_and_manifest(tmp_path: Path) -> None:
    client = FakeClient(zipped=True)
    path = s5.fetch_seas5("B", [2020, 2021], raw_dir=tmp_path, client=client)
    assert path.name == "seas5_s51_B_2020-2021.nc" and path.read_bytes() == b"netcdf"
    assert client.requests == [(s5.DATASET, s5.seas5_request("B", [2020, 2021]))]
    manifest = pd.read_csv(tmp_path / "manifest.csv", dtype=str)
    assert manifest[["season", "years", "system", "product_type"]].values.tolist() == [
        ["B", "2020-2021", "51", "monthly_mean"]
    ]


def test_fetch_raises_oserror_when_cds_fails(tmp_path: Path) -> None:
    class Failing:
        def retrieve(self, *args) -> None:
            raise RuntimeError("queue full")

    with pytest.raises(OSError, match="queue full"):
        s5.fetch_seas5("A", [2020], raw_dir=tmp_path, client=Failing())


def write_nc(path: Path, season: str, years: list[int], members: int, rate: float) -> None:
    """A SEAS5-shaped file: tprate (number, forecast_reference_time, forecastMonth, latitude, longitude)."""
    import xarray as xr

    leads = s5.lead_months(season)
    starts = [np.datetime64(f"{y}-{s5.START_MONTH[season]:02d}-01") for y in years]
    values = np.full((members, len(years), len(leads), 2, 2), rate)
    values[0] *= 3  # member 0 is wetter: the mean of [3r, r, r, ...] is checked below
    values[:, :, :, 0, 1] *= 2  # north-east cell twice as wet
    xr.Dataset(
        {"tprate": (("number", "forecast_reference_time", "forecastMonth", "latitude", "longitude"), values)},
        coords={
            "number": np.arange(members),
            "forecast_reference_time": starts,
            "forecastMonth": leads,
            "latitude": [-1.0, -2.0],  # north first
            "longitude": [29.0, 30.0],
        },
    ).to_netcdf(path)


def districts():
    import geopandas as gpd
    from shapely.geometry import box

    return gpd.GeoDataFrame(
        {"shapeName": ["West", "East"]},
        geometry=[box(28.6, -2.4, 29.4, -0.6), box(29.6, -1.4, 30.4, -0.6)],
        crs="EPSG:4326",
    )


def test_average_file_on_a_synthetic_grid(tmp_path: Path) -> None:
    path = tmp_path / "seas5.nc"
    write_nc(path, "B", [2020, 2021], members=4, rate=1e-8)
    table, members, cells = s5.average_file(path, "B", districts())
    assert members == {2020: 4, 2021: 4}
    assert cells == 3
    rows = table.set_index(["district", "year"])
    mean_rate = 1e-8 * (3 + 1 + 1 + 1) / 4
    season = mean_rate * 1000 * DAY * (31 + 30 + 31)
    assert rows.loc[("West", 2020), "rain_mm"] == pytest.approx(season)  # two cells, both plain
    assert rows.loc[("East", 2021), "rain_mm"] == pytest.approx(2 * season)  # the wetter cell
    assert set(table["season"]) == {"B"} and (table["start_month"] == 2).all()


def test_update_adds_only_requested_pairs_and_is_resumable(tmp_path: Path) -> None:
    calls = []

    def fetch(season, years):
        calls.append((season, years))
        path = tmp_path / f"{season}_{years[0]}.nc"
        write_nc(path, season, years, members=2, rate=1e-8)
        return path

    table, members, _ = s5.update(s5.read_table(tmp_path / "none.csv"), districts(), [("A", 2020), ("B", 2020)], fetch)
    assert calls == [("A", [2020]), ("B", [2020])]
    assert len(table) == 4 and members == {("A", 2020): 2, ("B", 2020): 2}
    out = tmp_path / "seas5.csv"
    table.to_csv(out, index=False)
    stored = s5.read_table(out)
    todo = sorted({("A", 2020), ("B", 2020), ("A", 2021)} - s5.stored_pairs(stored))
    assert todo == [("A", 2021)]
    table, _, _ = s5.update(stored, districts(), todo, fetch)
    assert calls[-1] == ("A", [2021]) and len(table) == 6


def test_missing_pairs_lists_incomplete_seasons() -> None:
    table = pd.DataFrame(
        {
            "district": ["West", "East", "West"],
            "season": ["A", "A", "B"],
            "year": [1981, 1981, 1981],
            "start_month": [8, 8, 2],
            "rain_mm": [1.0, 2.0, 3.0],
            "system": "51",
        }
    )
    missing = s5.missing_pairs(table, pd.Timestamp("1982-01-01"), n_districts=2)
    assert missing == [("B", 1981)]


def test_a_small_district_inside_one_coarse_cell_gets_weight() -> None:
    import geopandas as gpd
    from affine import Affine
    from shapely.geometry import box

    small = gpd.GeoDataFrame({"shapeName": ["Tiny"]}, geometry=[box(29.52, -1.18, 29.6, -1.1)], crs="EPSG:4326")
    names, weights = s5.coarse_weights(small, Affine(1, 0, 28, 0, -1, 0), (4, 4))
    assert names == ["Tiny"] and s5.check_weights(names, weights) == 1
    assert weights[0, 1, 1] > 0
