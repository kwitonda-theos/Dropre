import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import district_cci_sm as cci


def test_record_for_each_segment() -> None:
    assert cci.record_for((1978, 11)) == ("cdr", "v202505")
    assert cci.record_for((2024, 12)) == ("cdr", "v202505")
    assert cci.record_for((2025, 1)) == ("icdr", "v202505")
    assert cci.record_for((2026, 8)) == ("icdr", "v202505")
    assert cci.record_for((2026, 9)) == ("icdr", "v202505_2")
    with pytest.raises(ValueError):
        cci.record_for((1978, 10))


def test_request_batches_split_by_record_and_year_block() -> None:
    months = cci.months_between((1982, 11), (2026, 10))
    batches = cci.request_batches(months)
    assert sum(len(b[2]) for b in batches) == len(months)
    for record, version, batch in batches:
        assert {cci.record_for(m) for m in batch} == {(record, version)}
        assert batch[-1][0] - batch[0][0] < cci.YEARS_PER_REQUEST
    assert [b[:2] for b in batches[-2:]] == [("icdr", "v202505"), ("icdr", "v202505_2")]
    assert batches[-1][2] == [(2026, 9), (2026, 10)]


def test_request_fields() -> None:
    request = cci.cci_request("icdr", "v202505_2", [(2026, 9), (2026, 10)])
    assert request == {
        "variable": ["surface_soil_moisture_volumetric"],
        "type_of_sensor": ["combined"],
        "time_aggregation": ["month_average"],
        "type_of_record": ["icdr"],
        "version": ["v202505_2"],
        "year": ["2026"],
        "month": ["09", "10"],
        "day": ["01"],
    }


def test_file_month() -> None:
    assert cci.file_month("C3S-SOILMOISTURE-L3S-SSMV-COMBINED-MONTHLY-20200201000000-TCDR-v202505.0.0.nc") == (2020, 2)
    with pytest.raises(ValueError):
        cci.file_month("other.nc")


def test_district_rows_average_and_gap_rule() -> None:
    weights = np.zeros((3, 2, 2))
    weights[0] = [[1, 1], [0, 0]]  # top row, both cells valid
    weights[1] = [[0, 0], [1, 1]]  # bottom row: half the area has data
    weights[2] = [[0, 0], [0.4, 0.6]]  # 40 % of the area has data
    sm = np.array([[0.2, 0.4], [0.3, np.nan]])
    rows = cci.district_rows(sm, weights, ["a", "b", "c"], (2020, 3))
    assert list(rows.columns) == cci.COLUMNS
    assert rows["sm_m3"].iloc[0] == pytest.approx(0.3)
    assert rows["valid_fraction"].tolist() == pytest.approx([1.0, 0.5, 0.4])
    assert rows["sm_m3"].iloc[1] == pytest.approx(0.3)  # exactly MIN_VALID is kept
    assert np.isnan(rows["sm_m3"].iloc[2])  # below MIN_VALID is empty
    assert (rows["year"] == 2020).all() and (rows["month"] == 3).all()


class FakeClient:
    def __init__(self, members: list[str]):
        self.members, self.requests = members, []

    def retrieve(self, dataset: str, request: dict, target: str) -> None:
        self.requests.append((dataset, request))
        with zipfile.ZipFile(target, "w") as bundle:
            for name in self.members:
                bundle.writestr(name, b"netcdf")


def member(year: int, month: int) -> str:
    return f"C3S-SOILMOISTURE-L3S-SSMV-COMBINED-MONTHLY-{year}{month:02d}01000000-ICDR-v202505.2.0.nc"


def test_fetch_unpacks_wanted_months_and_writes_manifest(tmp_path: Path) -> None:
    client = FakeClient([member(2026, 9), member(2026, 10), member(2026, 11)])
    paths = cci.fetch_cci([(2026, 9), (2026, 10)], raw_dir=tmp_path, client=client)
    assert [p.name for p in paths] == [member(2026, 9), member(2026, 10)]
    assert client.requests[0][0] == "satellite-soil-moisture"
    assert not list(tmp_path.glob("*.zip"))
    manifest = pd.read_csv(tmp_path / "manifest.csv")
    assert manifest[["months", "type_of_record", "version"]].values.tolist() == [
        ["2026-09..2026-10", "icdr", "v202505_2"]
    ]
    assert cci.stored_months(tmp_path) == {(2026, 9), (2026, 10)}


def test_fetch_raises_oserror_when_cds_fails(tmp_path: Path) -> None:
    class Failing:
        def retrieve(self, *args) -> None:
            raise RuntimeError("queue full")

    with pytest.raises(OSError, match="queue full"):
        cci.fetch_cci([(2026, 9)], raw_dir=tmp_path, client=Failing())


def write_nc(path: Path, year: int, month: int, values: np.ndarray) -> None:
    import xarray as xr

    lats = np.array([-1.125, -1.375])  # north first, as in the CCI files
    lons = np.array([29.125, 29.375])
    xr.Dataset(
        {"sm": (("time", "lat", "lon"), values[None].astype("float32"))},
        coords={"time": [np.datetime64(f"{year}-{month:02d}-01")], "lat": lats, "lon": lons},
    ).to_netcdf(path)


def test_average_files_on_a_synthetic_grid(tmp_path: Path) -> None:
    import geopandas as gpd
    from shapely.geometry import box

    districts = gpd.GeoDataFrame(
        {"shapeName": ["West", "East"]},
        geometry=[box(29.0, -1.5, 29.25, -1.0), box(29.25, -1.5, 29.5, -1.0)],
        crs="EPSG:4326",
    )
    write_nc(tmp_path / member(2026, 9), 2026, 9, np.array([[0.2, 0.4], [0.3, np.nan]]))
    write_nc(tmp_path / member(2026, 10), 2026, 10, np.array([[0.1, 0.5], [0.3, 0.7]]))
    table = cci.average_files(sorted(tmp_path.glob("*.nc")), districts)
    assert list(table.columns) == cci.COLUMNS
    rows = table.set_index(["district", "year", "month"])
    assert rows.loc[("West", 2026, 9), "sm_m3"] == pytest.approx(0.25)
    assert rows.loc[("East", 2026, 9), "sm_m3"] == pytest.approx(0.4)  # half covered: kept
    assert rows.loc[("East", 2026, 9), "valid_fraction"] == pytest.approx(0.5)
    assert rows.loc[("East", 2026, 10), "sm_m3"] == pytest.approx(0.6)
