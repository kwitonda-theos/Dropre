"""Satellite soil moisture (ESA CCI SM, combined product) averaged to Rwanda's districts.

Source: Copernicus CDS dataset `satellite-soil-moisture` ("Soil moisture gridded
data from 1978 to present", DOI 10.24381/cds.d7782f18, licence CC-BY-4.0),
volumetric surface soil moisture (top 2-5 cm, m3/m3), combined active and
passive sensors, month averages on a global 0.25 degree grid. The request is

    variable          surface_soil_moisture_volumetric
    type_of_sensor    combined
    time_aggregation  month_average
    type_of_record    cdr | icdr      (see RECORDS)
    version           v202505 | v202505_2
    year, month, day  day "01"; CDS answers with a zip of one NetCDF per month

Which record and version holds a month (checked against CDS on 2026-12-17):

- CDR v202505: 1978-11 to 2024-12 (a 2025 CDR request is refused).
- ICDR v202505: 2025-01 to 2026-08.
- ICDR v202505_2: from 2026-09. CDS warns that v202505 is broken from
  2026-09-01 (many missing values) and asks for v202505_2 from that date.

Publication lag: the November 2026 month was in CDS on 2026-12-17 (the dataset
page was last updated 2026-12-15; the ICDR is "updated on a 10-day cycle with a
10-day latency"), so a month is published at most 17 days after it ends.

Each file holds `sm` (float32, NaN where there is no retrieval, for example under
dense forest, over lakes and in early years). District values use the same cell
weights as the other district tables (fraction of each cell inside the district).
`valid_fraction` is the weighted share of the district with data; `sm_m3` is left
empty when it is below MIN_VALID.

Writes `data/processed/cci_soil_moisture_district_monthly.csv`:
`district, year, month, sm_m3, valid_fraction`.

Run from `pipeline/`:  python -m dropre_pipeline.district_cci_sm
It downloads every month from 1978-11 to the previous calendar month that is
not already in `data/raw/cci_sm/monthly/`, then rebuilds the table from all
files there. A full first download is about 12 CDS requests.
"""

import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from dropre_pipeline import district_era5land, district_rainfall
from dropre_pipeline import refresh
from dropre_pipeline.paths import BOUNDARIES_FILE, CCI_SM_DIR, CCI_SM_FILE

DATASET = "satellite-soil-moisture"
VARIABLE = "surface_soil_moisture_volumetric"
FIRST_MONTH = (1978, 11)
# (first month, type_of_record, version): each record runs until the next one starts.
RECORDS = [((1978, 11), "cdr", "v202505"), ((2025, 1), "icdr", "v202505"), ((2026, 9), "icdr", "v202505_2")]
YEARS_PER_REQUEST = 5
MIN_VALID = 0.5
COLUMNS = ["district", "year", "month", "sm_m3", "valid_fraction"]
MANIFEST = ["file", "months", "type_of_record", "version", "retrieved_utc"]
FILE_MONTH = re.compile(r"-(\d{4})(\d{2})01000000-")

Month = tuple[int, int]


# ---------- requests ----------


def record_for(month: Month) -> tuple[str, str]:
    """(type_of_record, version) that holds `month`."""
    if month < FIRST_MONTH:
        raise ValueError(f"{month[0]}-{month[1]:02d} is before the first CCI month")
    record = [r for r in RECORDS if r[0] <= month][-1]
    return record[1], record[2]


def request_batches(months: list[Month]) -> list[tuple[str, str, list[Month]]]:
    """Group months into (type_of_record, version, months) requests of at most YEARS_PER_REQUEST years."""
    batches: dict[tuple[str, str, int], list[Month]] = {}
    for month in sorted(set(months)):
        record, version = record_for(month)
        block = (month[0] - FIRST_MONTH[0]) // YEARS_PER_REQUEST
        batches.setdefault((record, version, block), []).append(month)
    return [(record, version, wanted) for (record, version, _), wanted in batches.items()]


def cci_request(record: str, version: str, months: list[Month]) -> dict:
    """One CDS request: every listed year x every listed month (months CDS lacks are simply absent)."""
    return {
        "variable": [VARIABLE],
        "type_of_sensor": ["combined"],
        "time_aggregation": ["month_average"],
        "type_of_record": [record],
        "version": [version],
        "year": sorted({f"{y}" for y, _ in months}),
        "month": sorted({f"{m:02d}" for _, m in months}),
        "day": ["01"],
    }


def file_month(name: str) -> Month:
    """(year, month) from a CCI file name such as `...-MONTHLY-20200101000000-TCDR-v202505.0.0.nc`."""
    match = FILE_MONTH.search(name)
    if not match:
        raise ValueError(f"{name}: no YYYYMM01000000 date in the file name")
    return int(match.group(1)), int(match.group(2))


def fetch_cci(months: list[Month], raw_dir: Path = CCI_SM_DIR, client=None) -> list[Path]:
    """Download `months`, unpack the NetCDF files into `raw_dir` and return those for wanted months.

    Each request adds a manifest row. Raises OSError when CDS fails.
    """
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    client = client or refresh.cds_client()
    wanted, paths = set(months), []
    for record, version, batch in request_batches(months):
        (y0, m0), (y1, m1) = batch[0], batch[-1]
        archive = raw_dir / f"cci_sm_{record}_{version}_{y0}-{m0:02d}_{y1}-{m1:02d}.zip"
        try:
            client.retrieve(DATASET, cci_request(record, version, batch), str(archive))
        except Exception as error:  # cdsapi raises plain Exceptions and requests errors
            raise OSError(f"CDS {DATASET} {record} {version} {y0}-{m0:02d}..{y1}-{m1:02d}: {error}") from error
        try:
            with zipfile.ZipFile(archive) as bundle:
                for member in bundle.namelist():
                    if member.endswith(".nc") and file_month(member) in wanted:
                        bundle.extract(member, raw_dir)
                        paths.append(raw_dir / member)
        except zipfile.BadZipFile as error:
            raise OSError(f"{archive.name}: {error}") from error
        finally:
            archive.unlink(missing_ok=True)
        refresh.append_manifest(
            raw_dir / "manifest.csv",
            MANIFEST,
            {
                "file": archive.name,
                "months": f"{y0}-{m0:02d}..{y1}-{m1:02d}",
                "type_of_record": record,
                "version": version,
                "retrieved_utc": f"{refresh.utc_now():%Y-%m-%dT%H:%M:%SZ}",
            },
        )
    return sorted(paths)


def stored_months(raw_dir: Path = CCI_SM_DIR) -> set[Month]:
    return {file_month(p.name) for p in Path(raw_dir).glob("*.nc")}


# ---------- averaging ----------


def district_rows(sm: np.ndarray, weights: np.ndarray, names: list[str], month: Month) -> pd.DataFrame:
    """One row per district for one month's grid; `sm_m3` is NaN below MIN_VALID coverage."""
    means, valid = district_rainfall.district_means(sm, weights)
    means = np.where(valid >= MIN_VALID, means, np.nan)
    return pd.DataFrame(
        {"district": names, "year": month[0], "month": month[1], "sm_m3": means, "valid_fraction": valid}
    )[COLUMNS]


def read_window(path: Path, bounds: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(lats, lons, sm) of one monthly file, cropped to (west, south, east, north) plus a margin."""
    import xarray as xr

    west, south, east, north = bounds
    margin = refresh.CROP_MARGIN
    with xr.open_dataset(path) as ds:
        sm = ds["sm"].isel(time=0)
        lat = sm["lat"].values
        in_lat = (lat >= south - margin) & (lat <= north + margin)
        lon = sm["lon"].values
        in_lon = (lon >= west - margin) & (lon <= east + margin)
        window = sm.isel(lat=np.flatnonzero(in_lat), lon=np.flatnonzero(in_lon))
        return window["lat"].values, window["lon"].values, window.values.astype("float64")


def average_files(paths: list[Path], districts, name_field: str = "shapeName") -> pd.DataFrame:
    """The district table for every month in `paths` (the first file of a month, by name, wins)."""
    from affine import Affine

    by_month: dict[Month, Path] = {}
    for path in sorted(paths, key=lambda p: Path(p).name):
        by_month.setdefault(file_month(Path(path).name), Path(path))
    if not by_month:
        return pd.DataFrame(columns=COLUMNS)
    bounds = tuple(districts.to_crs("EPSG:4326").total_bounds)
    grid, names, weights, frames = None, None, None, []
    for month in sorted(by_month):
        lats, lons, sm = read_window(by_month[month], bounds)
        flip, (dx, west, dy, north), shape = district_era5land.grid_from_coords(lats, lons)
        if grid is None:
            grid = (shape, west, north)
            names, weights = district_rainfall.build_weights(
                districts, Affine(dx, 0, west, 0, -dy, north), shape, "EPSG:4326", name_field
            )
        elif (shape, west, north) != grid:
            raise ValueError(f"{by_month[month].name} is on a different grid from the first file")
        frames.append(district_rows(sm[::-1, :] if flip else sm, weights, names, month))
    out = pd.concat(frames, ignore_index=True)
    return out.sort_values(["district", "year", "month"], ignore_index=True)


# ---------- command ----------


def months_between(first: Month, last: Month) -> list[Month]:
    return [first] + refresh.months_after(first, last) if first <= last else []


def main() -> int:
    import geopandas as gpd

    try:
        until = refresh.previous_month(refresh.utc_now())
        missing = sorted(set(months_between(FIRST_MONTH, until)) - stored_months())
        if missing:
            print(f"Downloading {len(missing)} months, {missing[0][0]}-{missing[0][1]:02d} to {missing[-1][0]}-{missing[-1][1]:02d}")
            fetch_cci(missing)
        table = average_files(sorted(CCI_SM_DIR.glob("*.nc")), gpd.read_file(BOUNDARIES_FILE))
        if table.empty:
            raise ValueError(f"no CCI files in {CCI_SM_DIR}")
        refresh.write_table(table, CCI_SM_FILE, decimals=4)
    except (OSError, ValueError, KeyError) as error:
        print(f"district_cci_sm: failed: {error}", file=sys.stderr)
        return 1

    months = table[["year", "month"]].drop_duplicates()
    first, last = months.iloc[0], months.iloc[-1]
    print(f"Wrote {len(table)} rows ({table['district'].nunique()} districts, {len(months)} months, "
          f"{first['year']}-{first['month']:02d} to {last['year']}-{last['month']:02d}) to {CCI_SM_FILE}")
    empty = table.assign(decade=table["year"] // 10 * 10).groupby("decade")["sm_m3"].agg(lambda v: v.isna().mean())
    for decade, share in empty.items():
        print(f"  {decade}s: {share:.0%} of district-months empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
