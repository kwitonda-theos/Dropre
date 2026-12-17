import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import refresh as rf
from dropre_pipeline.reported_events import DISTRICTS

NAMES = sorted(DISTRICTS)


def rain_rows(year: int, month: int, value: float = 100.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "district": NAMES,
            "year": year,
            "month": month,
            "sub": np.nan,
            "file": rf.chirps_file(year, month),
            "rain_mm": value,
            "valid_fraction": 1.0,
        }
    )


def era5_rows(year: int, month: int, value: float = 20.0) -> pd.DataFrame:
    df = pd.DataFrame({"district": NAMES, "year": year, "month": month})
    for column in rf.ERA5_COLUMNS[3:]:
        df[column] = value
    return df


def cci_rows(year: int, month: int, value: float = 0.3) -> pd.DataFrame:
    return pd.DataFrame({"district": NAMES, "year": year, "month": month, "sm_m3": value, "valid_fraction": 1.0})


def cci_table(months, value: float = 0.3) -> pd.DataFrame:
    if not months:  # as district_cci_sm.average_files([]) does
        return pd.DataFrame(columns=["district", "year", "month", "sm_m3", "valid_fraction"])
    out = pd.concat([cci_rows(y, m, value) for y, m in months], ignore_index=True)
    return out.sort_values(["district", "year", "month"], ignore_index=True)


def seas5_rows(season: str, year: int, value: float = 400.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "district": NAMES,
            "season": season,
            "year": year,
            "start_month": rf.district_seas5.START_MONTH[season],
            "rain_mm": value,
            "system": "51",
        }
    )


def seas5_table(pairs, value: float = 400.0) -> pd.DataFrame:
    return pd.concat([seas5_rows(s, y, value) for s, y in pairs], ignore_index=True)


def fake_seas5_average(path, season, districts):
    """`path` is what the fake fetch returned: (season, years)."""
    fetched_season, years = path
    assert fetched_season == season
    return seas5_table([(season, y) for y in years], 500.0), {y: 51 for y in years}, 5


def rain_table(months) -> pd.DataFrame:
    return pd.concat([rain_rows(y, m) for y, m in months], ignore_index=True)


def era5_table(months, value: float = 20.0) -> pd.DataFrame:
    out = pd.concat([era5_rows(y, m, value) for y, m in months], ignore_index=True)
    return out.sort_values(["district", "year", "month"], ignore_index=True)


# ---------- months and tables ----------


def test_months_after_wraps_the_year_and_can_be_empty() -> None:
    assert rf.months_after((2025, 11), (2026, 2)) == [(2025, 12), (2026, 1), (2026, 2)]
    assert rf.months_after((2026, 2), (2026, 2)) == []
    assert rf.previous_month(datetime(2027, 1, 5, tzinfo=timezone.utc)) == (2026, 12)
    assert rf.previous_month(datetime(2027, 3, 1, tzinfo=timezone.utc)) == (2027, 2)


def test_chirps_url() -> None:
    assert rf.chirps_url(2026, 3) == (
        "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.2026.03.tif"
    )


def test_append_months_appends_and_replaces() -> None:
    table = rain_table([(2025, 11), (2025, 12)])
    out = rf.append_months(table, rain_rows(2026, 1, 50.0))
    assert len(out) == 90
    pd.testing.assert_frame_equal(out.iloc[:60], table)
    assert rf.last_month(out) == (2026, 1)

    replaced = rf.append_months(table, pd.concat([rain_rows(2025, 12, 7.0), rain_rows(2026, 1, 8.0)]), (2025, 12))
    assert len(replaced) == 90
    assert set(replaced.loc[replaced["month"] == 12, "rain_mm"]) == {7.0}
    assert set(replaced.loc[replaced["month"] == 11, "rain_mm"]) == {100.0}


def test_append_months_rejects_bad_months() -> None:
    table = rain_table([(2025, 12)])
    with pytest.raises(ValueError, match="2026-01: expected one row for each of the 30 districts, got 29 \\(missing Bugesera\\)"):
        rf.append_months(table, rain_rows(2026, 1).iloc[1:])
    with pytest.raises(ValueError, match="appears twice"):
        rf.append_months(table, rain_rows(2025, 12))
    with pytest.raises(ValueError, match="not contiguous: missing 2026-01"):
        rf.append_months(table, rain_rows(2026, 2))


def test_write_table_keeps_the_file_format(tmp_path) -> None:
    path = tmp_path / "rain.csv"
    rf.write_table(rain_table([(2025, 12)]).iloc[:1], path, 3)
    expected = (
        b"district,year,month,sub,file,rain_mm,valid_fraction\n"
        b"Bugesera,2025,12,,chirps-v3.0.2025.12.tif,100.000,1.000\n"
    )
    assert path.read_bytes() == expected  # a new file gets LF
    path.write_bytes(expected.replace(b"\n", b"\r\n"))  # as git checks it out on Windows
    rf.write_table(rain_table([(2025, 12)]).iloc[:1], path, 3)
    assert path.read_bytes() == expected.replace(b"\n", b"\r\n")


# ---------- averaging ----------


def square(name: str, west: float, north: float, size: float = 0.2):
    from shapely.geometry import box

    return {"shapeName": name, "geometry": box(west, north - size, west + size, north)}


def test_average_chirps_on_a_tiny_grid(tmp_path) -> None:
    import geopandas as gpd
    import rasterio
    from rasterio.transform import from_origin

    arr = np.where(np.arange(12)[None, :] < 6, 10.0, 30.0) * np.ones((12, 1))
    arr[4, 6] = -9999.0  # one missing cell inside district B
    path = tmp_path / "chirps-v3.0.2026.01.tif"
    with rasterio.open(
        path, "w", driver="GTiff", height=12, width=12, count=1, dtype="float32", crs="EPSG:4326",
        transform=from_origin(29.0, -1.0, 0.1, 0.1), nodata=-9999.0,
    ) as dst:
        dst.write(arr.astype("float32"), 1)
    districts = gpd.GeoDataFrame([square("A", 29.4, -1.4), square("B", 29.6, -1.4)], crs="EPSG:4326")

    out = rf.average_chirps(path, districts)
    assert list(out.columns) == rf.RAIN_COLUMNS
    assert list(out["district"]) == ["A", "B"]
    assert set(out["year"]) == {2026} and set(out["month"]) == {1}
    assert set(out["file"]) == {"chirps-v3.0.2026.01.tif"}
    assert out["rain_mm"].tolist() == [10.0, 30.0]
    assert out["valid_fraction"].tolist() == [1.0, 0.75]


def test_average_era5land_on_a_tiny_netcdf(tmp_path) -> None:
    import geopandas as gpd
    import xarray as xr

    lats = np.array([-1.05, -1.15, -1.25, -1.35])
    lons = np.array([29.05, 29.15, 29.25, 29.35])
    left = np.arange(4)[None, None, :] < 2
    t2m = np.where(left, 293.15, 298.15) * np.ones((2, 4, 1))
    t2m[1] += 1.0
    data = {
        "t2m": t2m,
        "d2m": t2m - 5.0,
        "swvl1": np.full((2, 4, 4), 0.3),
        "swvl2": np.full((2, 4, 4), 0.4),
    }
    ds = xr.Dataset(
        {k: (("valid_time", "latitude", "longitude"), v) for k, v in data.items()},
        coords={"valid_time": pd.to_datetime(["2026-10-01", "2026-11-01"]), "latitude": lats, "longitude": lons},
    )
    path = tmp_path / "era5.nc"
    ds.to_netcdf(path)
    from shapely.geometry import box

    # Cells are 0.1 degrees from 29.0 to 29.4 east and -1.0 to -1.4 north: A is the west half, B the east half.
    districts = gpd.GeoDataFrame(
        {"shapeName": ["A", "B"], "geometry": [box(29.0, -1.4, 29.2, -1.0), box(29.2, -1.4, 29.4, -1.0)]},
        crs="EPSG:4326",
    )

    out = rf.average_era5land(path, districts, [(2026, 10)])
    assert list(out.columns) == rf.ERA5_COLUMNS
    assert out[["district", "year", "month"]].values.tolist() == [["A", 2026, 10], ["B", 2026, 10]]
    assert out["temp_c"].tolist() == pytest.approx([20.0, 25.0])
    assert out["dewpoint_c"].tolist() == pytest.approx([15.0, 20.0])
    assert out["soil_m3_l2"].tolist() == pytest.approx([0.4, 0.4])
    assert out["valid_fraction_air"].tolist() == [1.0, 1.0]


# ---------- downloads ----------


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example", code, "reason", {}, None)


def test_fetch_chirps_stops_on_404_and_raises_on_other_errors(tmp_path, monkeypatch) -> None:
    def fail(code):
        def download(url, path):
            raise http_error(code)

        return download

    monkeypatch.setattr(rf, "_download", fail(404))
    assert rf.fetch_chirps(2026, 11, tmp_path) is None
    monkeypatch.setattr(rf, "_download", fail(500))
    with pytest.raises(OSError, match="HTTP 500"):
        rf.fetch_chirps(2026, 11, tmp_path)
    monkeypatch.setattr(rf, "_download", fail(429))
    with pytest.raises(OSError, match="HTTP 429"):
        rf.fetch_chirps(2026, 11, tmp_path, pause=0)
    assert not (tmp_path / "manifest.csv").exists()


def test_fetch_chirps_retries_once_on_429_and_writes_the_manifest(tmp_path, monkeypatch) -> None:
    calls = []

    def download(url, path):
        calls.append(url)
        if len(calls) == 1:
            raise http_error(429)
        Path(path).write_bytes(b"tif")

    monkeypatch.setattr(rf, "_download", download)
    monkeypatch.setattr(rf, "utc_now", lambda: datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc))
    assert rf.fetch_chirps(2026, 10, tmp_path, pause=0) == tmp_path / "chirps-v3.0.2026.10.tif"
    assert len(calls) == 2
    rf.fetch_chirps(2026, 9, tmp_path, pause=0)
    assert (tmp_path / "manifest.csv").read_text().splitlines() == [
        "file,month,url,retrieved_utc",
        f"chirps-v3.0.2026.10.tif,2026-10,{rf.chirps_url(2026, 10)},2026-12-16T06:00:00Z",
        f"chirps-v3.0.2026.09.tif,2026-09,{rf.chirps_url(2026, 9)},2026-12-16T06:00:00Z",
    ]


def test_era5_request_names_dataset_variables_area_and_months() -> None:
    request = rf.era5_request([(2025, 11), (2025, 12), (2026, 1)])
    assert request["variable"] == rf.ERA5_VARIABLES
    assert request["area"] == [-0.9, 28.7, -3.0, 31.0]
    assert request["year"] == ["2025", "2026"]
    assert request["month"] == ["01", "11", "12"]
    assert request["product_type"] == ["monthly_averaged_reanalysis"]
    assert request["data_format"] == "netcdf" and request["download_format"] == "unarchived"


def test_cds_client_reads_the_environment(monkeypatch) -> None:
    import cdsapi

    seen = {}

    class Client:
        def __init__(self, url=None, key=None, **kwargs):
            seen.update(url=url, key=key)

    monkeypatch.setattr(cdsapi, "Client", Client)
    monkeypatch.setenv("CDS_API_URL", "https://cds.example/api")
    monkeypatch.setenv("CDS_API_KEY", "secret")
    rf.cds_client()
    assert seen == {"url": "https://cds.example/api", "key": "secret"}
    monkeypatch.delenv("CDS_API_URL")
    monkeypatch.delenv("CDS_API_KEY")
    rf.cds_client()
    assert seen == {"url": None, "key": None}  # cdsapi then reads ~/.cdsapirc


def test_cds_client_turns_a_missing_configuration_into_oserror(monkeypatch) -> None:
    import cdsapi

    def Client(**kwargs):
        raise Exception("Missing/incomplete configuration file: /home/x/.cdsapirc")

    monkeypatch.setattr(cdsapi, "Client", Client)
    with pytest.raises(OSError, match="CDS client: Missing/incomplete configuration file: /home/x/.cdsapirc"):
        rf.cds_client()


def test_fetch_era5land_downloads_once_and_records_it(tmp_path, monkeypatch) -> None:
    requests = []

    class Client:
        def retrieve(self, dataset, request, target):
            requests.append((dataset, request))
            Path(target).write_bytes(b"nc")

    monkeypatch.setattr(rf, "utc_now", lambda: datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc))
    path = rf.fetch_era5land([(2025, 10), (2025, 11)], tmp_path, Client())
    assert path == tmp_path / "era5land_monthly_2025-10_2025-11.nc"
    assert requests == [(rf.ERA5_DATASET, rf.era5_request([(2025, 10), (2025, 11)]))]
    lines = (tmp_path / "manifest.csv").read_text().splitlines()
    assert lines[0] == "file,years,variables,area_NWSE,retrieved_utc"
    assert lines[1].startswith("era5land_monthly_2025-10_2025-11.nc,2025-10..2025-11,2m_temperature;")
    assert lines[1].endswith(",-0.9;28.7;-3.0;31.0,2026-12-16T06:00:00Z")

    class Failing:
        def retrieve(self, dataset, request, target):
            raise Exception("queue full")

    with pytest.raises(OSError, match="queue full"):
        rf.fetch_era5land([(2025, 10)], tmp_path, Failing())


# ---------- updates ----------


def fake_average_chirps(path, districts):
    year, month = int(Path(path).name[12:16]), int(Path(path).name[17:19])
    return rain_rows(year, month, 50.0)


def test_update_rain_appends_until_the_first_missing_month(monkeypatch) -> None:
    monkeypatch.setattr(rf, "average_chirps", fake_average_chirps)
    asked = []

    def fetch(year, month):
        asked.append((year, month))
        return None if (year, month) == (2026, 3) else Path(rf.chirps_file(year, month))

    table, added = rf.update_rain(rain_table([(2025, 12)]), None, (2026, 5), fetch)
    assert added == [(2026, 1), (2026, 2)]
    assert asked == [(2026, 1), (2026, 2), (2026, 3)]
    assert rf.last_month(table) == (2026, 2)


def test_update_era5_replaces_the_last_three_months_and_stops_at_a_gap(monkeypatch) -> None:
    stored = [(2025, 9), (2025, 10), (2025, 11), (2025, 12)]
    returned = [(2025, 10), (2025, 11), (2025, 12), (2026, 1), (2026, 3)]
    asked = []

    def fetch(months):
        asked.append(months)
        return "file.nc"

    monkeypatch.setattr(
        rf, "average_era5land", lambda path, districts, months: era5_table([m for m in returned if m in months], 9.0)
    )
    table, kept, replaced = rf.update_era5(era5_table(stored), None, (2026, 3), fetch)
    assert asked == [[(2025, 10), (2025, 11), (2025, 12), (2026, 1), (2026, 2), (2026, 3)]]
    assert replaced == [(2025, 10), (2025, 11), (2025, 12)]
    assert kept == [(2025, 10), (2025, 11), (2025, 12), (2026, 1)]
    assert rf.last_month(table) == (2026, 1)
    by_month = table.groupby(["year", "month"])["temp_c"].first()
    assert by_month[(2025, 9)] == 20.0 and by_month[(2025, 10)] == 9.0
    assert list(table.columns) == rf.ERA5_COLUMNS
    assert table.equals(table.sort_values(["district", "year", "month"], ignore_index=True))


def test_update_era5_fails_when_a_stored_month_is_not_returned(monkeypatch) -> None:
    monkeypatch.setattr(rf, "average_era5land", lambda path, districts, months: era5_table([(2025, 11), (2025, 12)]))
    with pytest.raises(ValueError, match="no data for stored month 2025-10"):
        rf.update_era5(era5_table([(2025, 10), (2025, 11), (2025, 12)]), None, (2025, 12), lambda months: "x")


def test_changed_labels_counts_flips_on_shared_keys() -> None:
    def labels(flags):
        return pd.DataFrame(
            {
                "district": ["A", "B", "C"][: len(flags)],
                "season": "A",
                "year": 2020,
                "drought_moderate_or_worse": pd.array([f[0] for f in flags], dtype="boolean"),
                "drought_severe_or_worse": pd.array([f[1] for f in flags], dtype="boolean"),
            }
        )

    before = labels([(True, False), (False, False)])
    after = labels([(True, True), (False, False), (True, True)])
    assert rf.changed_labels(before, after) == 1
    assert rf.changed_labels(labels([(None, None)]), labels([(None, None)])) == 0
    assert rf.changed_labels(labels([(None, None)]), labels([(False, False)])) == 1


# ---------- command ----------


@pytest.fixture
def command(tmp_path, monkeypatch):
    import geopandas as gpd

    rain_path, era5_path = tmp_path / "rain.csv", tmp_path / "era5.csv"
    rf.write_table(rain_table([(2025, 11), (2025, 12)]), rain_path, 3)
    rf.write_table(era5_table([(2025, 9), (2025, 10), (2025, 11), (2025, 12)]), era5_path, 4)
    cci_path = tmp_path / "cci.csv"
    rf.write_table(cci_table([(2025, 11), (2025, 12)]), cci_path, 4)
    seas5_path = tmp_path / "seas5.csv"
    stored = [(s, y) for s in ("A", "B") for y in range(1981, 2026)]
    rf.write_table(seas5_table(stored), seas5_path, 4)
    monkeypatch.setattr(rf, "SEAS5_FILE", seas5_path)
    monkeypatch.setattr(rf.district_seas5, "fetch_seas5", lambda season, years, client=None: (season, years))
    monkeypatch.setattr(rf.district_seas5, "average_file", fake_seas5_average)
    labels_path = tmp_path / "labels.csv"
    labels_path.write_text("district,season,year,drought_moderate_or_worse,drought_severe_or_worse\nA,A,2020,True,False\n")
    monkeypatch.setattr(rf, "RAIN_FILE", rain_path)
    monkeypatch.setattr(rf, "ERA5_FILE", era5_path)
    monkeypatch.setattr(rf, "CCI_SM_FILE", cci_path)
    monkeypatch.setattr(rf, "LABELS_OUT", labels_path)
    # CCI: January 2026 is published, February not yet.
    monkeypatch.setattr(rf.district_cci_sm, "fetch_cci", lambda months, client=None: [m for m in months if m <= (2026, 1)])
    monkeypatch.setattr(rf.district_cci_sm, "average_files", lambda months, districts: cci_table(months, 0.2))
    monkeypatch.setattr(gpd, "read_file", lambda path: None)
    monkeypatch.setattr(rf, "utc_now", lambda: datetime(2026, 3, 10, tzinfo=timezone.utc))
    monkeypatch.setattr(rf, "average_chirps", fake_average_chirps)
    monkeypatch.setattr(rf, "average_era5land", lambda path, districts, months: era5_table(months[:-1], 9.0))
    monkeypatch.setattr(rf, "fetch_chirps", lambda y, m: Path(rf.chirps_file(y, m)) if (y, m) <= (2026, 1) else None)
    monkeypatch.setattr(rf, "fetch_era5land", lambda months, client=None: "file.nc")
    monkeypatch.setattr(rf, "cds_client", lambda: object())
    runs = []
    monkeypatch.setattr(rf.climate_indices, "main", lambda: runs.append("indices") or 0)
    monkeypatch.setattr(rf.drought_labels, "main", lambda: runs.append("labels") or 0)
    return rain_path, era5_path, runs, cci_path


def test_command_appends_replaces_and_rebuilds(command, capsys) -> None:
    rain_path, era5_path, runs, cci_path = command
    assert rf.main() == 0
    rain = pd.read_csv(rain_path)
    era5 = pd.read_csv(era5_path)
    assert rf.last_month(rain) == (2026, 1)
    assert rf.last_month(era5) == (2026, 1)  # February not yet published
    assert set(era5.loc[era5["year"] == 2026, "temp_c"]) == {9.0}
    assert set(era5.loc[(era5["year"] == 2025) & (era5["month"] >= 10), "temp_c"]) == {9.0}
    assert set(era5.loc[era5["month"] == 9, "temp_c"]) == {20.0}
    assert runs == ["indices", "labels"]
    out = capsys.readouterr().out
    assert "CHIRPS v3: added 2026-01; table ends 2026-01" in out
    assert "ERA5-Land: re-fetched 2025-11 to 2026-01" not in out  # re-fetch is the last 3 *stored* months
    assert "ERA5-Land: re-fetched 2025-10 to 2025-12, added 2026-01; table ends 2026-01" in out
    assert "ESA CCI soil moisture: added 2026-01; table ends 2026-01" in out
    assert "Existing labels with a changed moderate or severe flag: 0 of 1" in out
    # 10 March 2026: the February start (Season B, kept) is released; Season A is not kept.
    assert "ECMWF SEAS5 forecasts: added B 2026" in out
    seas5 = pd.read_csv(rf.SEAS5_FILE)
    assert set(seas5.loc[seas5["year"] == 2026, "season"]) == {"B"}
    assert set(seas5.loc[seas5["year"] == 2026, "rain_mm"]) == {500.0}
    cci = pd.read_csv(cci_path)
    assert rf.last_month(cci) == (2026, 1)
    assert set(cci.loc[cci["year"] == 2026, "sm_m3"]) == {0.2}
    assert set(cci.loc[cci["year"] == 2025, "sm_m3"]) == {0.3}

    rain_bytes = rain_path.read_bytes()
    assert rf.main() == 0
    assert rain_path.read_bytes() == rain_bytes  # nothing new: byte-identical


def test_command_failure_writes_nothing(command, monkeypatch, capsys) -> None:
    rain_path, era5_path, runs, cci_path = command
    before = rain_path.read_bytes(), era5_path.read_bytes(), cci_path.read_bytes()

    def fail(months, client=None):
        raise OSError("CDS reanalysis-era5-land-monthly-means: unauthorised")

    monkeypatch.setattr(rf, "fetch_era5land", fail)
    assert rf.main() == 1
    assert capsys.readouterr().err.startswith("refresh: failed: CDS")
    assert (rain_path.read_bytes(), era5_path.read_bytes(), cci_path.read_bytes()) == before
    assert runs == []


def test_command_cci_failure_writes_nothing(command, monkeypatch, capsys) -> None:
    rain_path, era5_path, runs, cci_path = command
    before = rain_path.read_bytes(), era5_path.read_bytes(), cci_path.read_bytes()

    def fail(months, client=None):
        raise OSError("CDS satellite-soil-moisture: queue full")

    monkeypatch.setattr(rf.district_cci_sm, "fetch_cci", fail)
    assert rf.main() == 1
    assert "satellite-soil-moisture" in capsys.readouterr().err
    assert (rain_path.read_bytes(), era5_path.read_bytes(), cci_path.read_bytes()) == before
    assert runs == []


def test_update_cci_appends_until_the_first_unpublished_month(monkeypatch) -> None:
    monkeypatch.setattr(rf.district_cci_sm, "average_files", lambda months, districts: cci_table(months, 0.2))
    stored = cci_table([(2026, 9), (2026, 10)])
    table, added = rf.update_cci(stored, None, (2027, 1), lambda months: [m for m in months if m != (2026, 12)])
    assert added == [(2026, 11)]  # December missing: January is not stored after the gap
    assert rf.last_month(table) == (2026, 11)
    same, none = rf.update_cci(stored, None, (2026, 10), lambda months: pytest.fail("nothing to fetch"))
    assert none == [] and same is stored


def test_update_cci_rejects_a_month_missing_districts(monkeypatch) -> None:
    monkeypatch.setattr(rf.district_cci_sm, "average_files", lambda months, districts: cci_table(months).iloc[1:])
    with pytest.raises(ValueError, match="30 districts"):
        rf.update_cci(cci_table([(2026, 9)]), None, (2026, 10), lambda months: months)


def test_command_fails_cleanly_before_downloading_without_cds_credentials(command, monkeypatch, capsys) -> None:
    rain_path, era5_path, runs, cci_path = command
    before = rain_path.read_bytes()

    def no_client():
        raise OSError("CDS client: Missing/incomplete configuration file: /home/x/.cdsapirc")

    chirps_calls = []
    monkeypatch.setattr(rf, "cds_client", no_client)
    monkeypatch.setattr(rf, "fetch_chirps", lambda y, m: chirps_calls.append((y, m)))
    assert rf.main() == 1
    assert capsys.readouterr().err.startswith("refresh: failed: CDS client:")
    assert chirps_calls == []
    assert rain_path.read_bytes() == before
    assert runs == []


def test_update_seas5_adds_a_released_start_for_a_kept_season(monkeypatch) -> None:
    monkeypatch.setattr(rf.random_forest, "KEPT_EXTRA_FEATURES", {"A": [], "B": ["seas5_rain_anomaly"]})
    monkeypatch.setattr(rf.district_seas5, "average_file", fake_seas5_average)
    stored = seas5_table([(s, y) for s in ("A", "B") for y in range(1981, 2026)])
    calls = []

    def fetch(season, years):
        calls.append((season, years))
        return season, years

    table, added = rf.update_seas5(stored, None, pd.Timestamp("2026-02-14"), fetch)
    assert added == [("B", 2026)] and calls == [("B", [2026])]
    assert len(table) == len(stored) + 30


def test_update_seas5_skips_an_unreleased_start(monkeypatch) -> None:
    monkeypatch.setattr(rf.random_forest, "KEPT_EXTRA_FEATURES", {"A": ["seas5_rain_anomaly"], "B": ["seas5_rain_anomaly"]})
    stored = seas5_table([(s, y) for s in ("A", "B") for y in range(1981, 2026)] + [("B", 2026)])
    table, added = rf.update_seas5(stored, None, pd.Timestamp("2026-08-13"), lambda *a: pytest.fail("not released"))
    assert added == [] and table is stored


def test_update_seas5_rejects_a_forecast_missing_districts(monkeypatch) -> None:
    monkeypatch.setattr(rf.random_forest, "KEPT_EXTRA_FEATURES", {"A": [], "B": ["seas5_rain_anomaly"]})

    def partial(path, season, districts):
        table, members, cells = fake_seas5_average(path, season, districts)
        return table.iloc[1:], members, cells

    monkeypatch.setattr(rf.district_seas5, "average_file", partial)
    stored = seas5_table([(s, y) for s in ("A", "B") for y in range(1981, 2026)])
    with pytest.raises(ValueError, match="30 districts"):
        rf.update_seas5(stored, None, pd.Timestamp("2026-03-01"), lambda season, years: (season, years))


def test_command_seas5_failure_writes_nothing(command, monkeypatch, capsys) -> None:
    rain_path, era5_path, runs, cci_path = command
    before = rain_path.read_bytes(), era5_path.read_bytes(), cci_path.read_bytes(), rf.SEAS5_FILE.read_bytes()

    def fail(season, years, client=None):
        raise OSError("CDS seasonal-monthly-single-levels: queue full")

    monkeypatch.setattr(rf.district_seas5, "fetch_seas5", fail)
    assert rf.main() == 1
    assert "seasonal-monthly-single-levels" in capsys.readouterr().err
    assert (rain_path.read_bytes(), era5_path.read_bytes(), cci_path.read_bytes(), rf.SEAS5_FILE.read_bytes()) == before
    assert runs == []
