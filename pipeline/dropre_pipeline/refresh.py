"""Bring the district climate tables up to the latest month the sources have published.

Appends new CHIRPS v3 months to `rainfall_district.csv`, new ERA5-Land months
to `era5land_district_monthly.csv` (re-fetching the last 3 stored ERA5-Land
months, which are preliminary) and new ESA CCI satellite soil-moisture months
to `cci_soil_moisture_district_monthly.csv`, adds each newly released ECMWF
SEAS5 forecast for the seasons whose forest uses it to
`seas5_district_season.csv`, then reruns the climate-index and drought-label
commands. It needs no raw history: only months after the last
stored one are downloaded. Nothing is written unless every source downloads
and validates.

Run from `pipeline/`:  python -m dropre_pipeline.refresh
"""

import csv
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from dropre_pipeline import (
    climate_indices,
    district_cci_sm,
    district_era5land,
    district_rainfall,
    district_seas5,
    drought_labels,
    random_forest,
)
from dropre_pipeline.baselines import TARGETS, read_labels
from dropre_pipeline.drought_labels import ERA5_FILE, LABELS_OUT, RAIN_FILE
from dropre_pipeline.paths import BOUNDARIES_FILE, CCI_SM_FILE, RAW_DIR, SEAS5_FILE
from dropre_pipeline.reported_events import DISTRICTS

CHIRPS_BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/"
CHIRPS_DIR = RAW_DIR / "chirps3" / "monthly"
ERA5_DIR = RAW_DIR / "era5land" / "monthly"
CHIRPS_MANIFEST = ["file", "month", "url", "retrieved_utc"]
ERA5_MANIFEST = ["file", "years", "variables", "area_NWSE", "retrieved_utc"]
RAIN_COLUMNS = ["district", "year", "month", "sub", "file", "rain_mm", "valid_fraction"]
ERA5_COLUMNS = ["district", "year", "month"] + district_era5land.COLUMNS

ERA5_DATASET = "reanalysis-era5-land-monthly-means"
ERA5_VARIABLES = [
    "2m_temperature",
    "2m_dewpoint_temperature",
    "volumetric_soil_water_layer_1",
    "volumetric_soil_water_layer_2",
]
ERA5_AREA = [-0.9, 28.7, -3.0, 31.0]  # N, W, S, E, as in the existing manifest
ERA5_REFETCH = 3  # trailing stored months re-downloaded: ERA5T values get revised
# Degrees added around the districts when cropping the Africa CHIRPS grid.
CROP_MARGIN = 0.2

Month = tuple[int, int]


# ---------- months and tables ----------


def months_after(last: Month, until: Month) -> list[Month]:
    """Every (year, month) after `last` up to and including `until`."""
    out = []
    year, month = last
    while True:
        month += 1
        if month > 12:
            year, month = year + 1, 1
        if (year, month) > until:
            return out
        out.append((year, month))


def previous_month(now: datetime) -> Month:
    return (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)


def last_month(table: pd.DataFrame) -> Month:
    row = table[["year", "month"]].sort_values(["year", "month"]).iloc[-1]
    return int(row["year"]), int(row["month"])


def append_months(table: pd.DataFrame, new_rows: pd.DataFrame, replace_from: Month | None = None) -> pd.DataFrame:
    """`table` without its months from `replace_from` on, plus `new_rows`, in the table's order.

    Stored rows keep their order and new months follow, each in `new_rows`' own
    district order. Raises ValueError when a new month lacks one of the 30
    districts, a (district, year, month) repeats, or the months are not contiguous.
    """
    kept = table
    if replace_from is not None:
        ym = list(zip(table["year"], table["month"]))
        kept = table[[m < replace_from for m in ym]]
    if new_rows.empty:
        return kept.reset_index(drop=True)
    for (year, month), rows in new_rows.groupby(["year", "month"]):
        missing = DISTRICTS - set(rows["district"])
        if missing or len(rows) != len(DISTRICTS):
            raise ValueError(
                f"{year}-{month:02d}: expected one row for each of the 30 districts, got {len(rows)}"
                + (f" (missing {', '.join(sorted(missing))})" if missing else "")
            )
    out = pd.concat([kept, new_rows[table.columns]], ignore_index=True)
    if out.duplicated(["district", "year", "month"]).any():
        raise ValueError("a district and month appears twice")
    stored = sorted(set(zip(out["year"].astype(int), out["month"].astype(int))))
    expected = [stored[0]] + months_after(stored[0], stored[-1])
    if stored != expected:
        gaps = sorted(set(expected) - set(stored))
        raise ValueError(f"months are not contiguous: missing {', '.join(f'{y}-{m:02d}' for y, m in gaps[:5])}")
    return out


# ---------- CHIRPS ----------


def chirps_file(year: int, month: int) -> str:
    return f"chirps-v3.0.{year}.{month:02d}.tif"


def chirps_url(year: int, month: int) -> str:
    return CHIRPS_BASE + chirps_file(year, month)


def average_chirps(tif_path: Path, districts, name_field: str = "shapeName") -> pd.DataFrame:
    """District rows in the `rainfall_district.csv` columns for one monthly GeoTIFF.

    Weights are plain area fractions (no cropland), on a window of the grid
    around the districts so the Africa-wide file stays small in memory.
    """
    import rasterio
    from rasterio.windows import from_bounds

    year, month, _ = district_rainfall.parse_date(Path(tif_path).name, district_rainfall.DEFAULT_DATE_REGEX)
    with rasterio.open(tif_path) as src:
        west, south, east, north = districts.to_crs(src.crs).total_bounds
        window = from_bounds(
            west - CROP_MARGIN, south - CROP_MARGIN, east + CROP_MARGIN, north + CROP_MARGIN, src.transform
        ).round_offsets().round_lengths()
        arr = src.read(1, window=window).astype("float64")
        transform, crs, nodata = src.window_transform(window), src.crs, src.nodata
    names, weights = district_rainfall.build_weights(districts, transform, arr.shape, crs, name_field)
    means, valid = district_rainfall.district_means(arr, weights, nodata)
    return pd.DataFrame(
        {
            "district": names,
            "year": year,
            "month": month,
            "sub": np.nan,
            "file": Path(tif_path).name,
            "rain_mm": np.round(means, 3),
            "valid_fraction": np.round(valid, 3),
        }
    )[RAIN_COLUMNS]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def append_manifest(path: Path, columns: list[str], row: dict) -> None:
    """Append one row, writing the header first when the file is new."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(row)


def line_ending(path: Path) -> str:
    """The line ending an existing file uses (git may check out CRLF on Windows), else LF."""
    try:
        with open(path, "rb") as handle:
            return "\r\n" if handle.readline().endswith(b"\r\n") else "\n"
    except FileNotFoundError:
        return "\n"


def write_table(df: pd.DataFrame, path: Path, decimals: int) -> None:
    """Write atomically in the table's existing format: its line ending, fixed decimals, empty for missing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ending = line_ending(path)
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        df.to_csv(tmp, index=False, float_format=f"%.{decimals}f", lineterminator=ending)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


# ---------- downloads ----------


def _download(url: str, path: Path, timeout: float = 120) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "dropre-pipeline"})
    tmp = path.with_name(path.name + ".part")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, open(tmp, "wb") as handle:
            while chunk := response.read(1 << 20):
                handle.write(chunk)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def fetch_chirps(year: int, month: int, raw_dir: Path = CHIRPS_DIR, pause: float = 60) -> Path | None:
    """Download one monthly GeoTIFF; None when the server does not have it yet (HTTP 404).

    A 429 (too many requests) waits `pause` seconds and tries once more. Any
    other failure raises OSError.
    """
    url = chirps_url(year, month)
    path = Path(raw_dir) / chirps_file(year, month)
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(2):
        try:
            _download(url, path)
            break
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code == 429 and attempt == 0:
                time.sleep(pause)
                continue
            raise OSError(f"{url}: HTTP {error.code} {error.reason}") from error
    append_manifest(
        Path(raw_dir) / "manifest.csv",
        CHIRPS_MANIFEST,
        {"file": path.name, "month": f"{year}-{month:02d}", "url": url, "retrieved_utc": f"{utc_now():%Y-%m-%dT%H:%M:%SZ}"},
    )
    return path


def era5_request(months: list[Month]) -> dict:
    """One CDS request covering `months` (every listed year x every listed month; extras are dropped later)."""
    return {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": list(ERA5_VARIABLES),
        "year": sorted({f"{y}" for y, _ in months}),
        "month": sorted({f"{m:02d}" for _, m in months}),
        "time": ["00:00"],
        "data_format": "netcdf",
        "download_format": "unarchived",
        "area": list(ERA5_AREA),
    }


def cds_client():
    """A cdsapi client from CDS_API_URL / CDS_API_KEY when set, else from ~/.cdsapirc.

    Raises OSError when cdsapi rejects the configuration (it raises plain
    Exceptions, naming only the rc file path, never the key).
    """
    import cdsapi

    try:
        return cdsapi.Client(
            url=os.environ.get("CDS_API_URL") or None, key=os.environ.get("CDS_API_KEY") or None, quiet=True, progress=False
        )
    except Exception as error:
        raise OSError(f"CDS client: {error}") from error


def fetch_era5land(months: list[Month], raw_dir: Path = ERA5_DIR, client=None) -> Path:
    """Download `months` of ERA5-Land monthly means as one NetCDF file. Months not yet published are simply absent."""
    (y0, m0), (y1, m1) = months[0], months[-1]
    path = Path(raw_dir) / f"era5land_monthly_{y0}-{m0:02d}_{y1}-{m1:02d}.nc"
    path.parent.mkdir(parents=True, exist_ok=True)
    client = client or cds_client()
    try:
        client.retrieve(ERA5_DATASET, era5_request(months), str(path))
    except Exception as error:  # cdsapi raises plain Exceptions and requests errors
        raise OSError(f"CDS {ERA5_DATASET}: {error}") from error
    append_manifest(
        Path(raw_dir) / "manifest.csv",
        ERA5_MANIFEST,
        {
            "file": path.name,
            "years": f"{y0}-{m0:02d}..{y1}-{m1:02d}",
            "variables": ";".join(ERA5_VARIABLES),
            "area_NWSE": ";".join(str(v) for v in ERA5_AREA),
            "retrieved_utc": f"{utc_now():%Y-%m-%dT%H:%M:%SZ}",
        },
    )
    return path


def average_era5land(nc_path: Path, districts, months: list[Month], name_field: str = "shapeName") -> pd.DataFrame:
    """District rows in the `era5land_district_monthly.csv` columns for the wanted months the file holds."""
    from affine import Affine

    data = district_era5land.read_file(Path(nc_path))
    flip, (dx, west, dy, north), shape = district_era5land.grid_from_coords(data["lats"], data["lons"])
    names, weights = district_rainfall.build_weights(
        districts, Affine(dx, 0, west, 0, -dy, north), shape, "EPSG:4326", name_field
    )
    fields = {k: (v[:, ::-1, :] if flip else v) for k, v in data["fields"].items()}
    wanted = set(months)
    records = []
    years, month_numbers = district_era5land.months_from_times(data["times"])
    for i, key in enumerate(zip(years.tolist(), month_numbers.tolist())):
        if key not in wanted:
            continue
        columns = district_era5land.rows_for_month(fields, i, weights)
        for d, name in enumerate(names):
            records.append([name, key[0], key[1]] + [round(float(columns[c][d]), 4) for c in district_era5land.COLUMNS])
    out = pd.DataFrame(records, columns=ERA5_COLUMNS)
    return out.sort_values(["district", "year", "month"], ignore_index=True)


# ---------- refresh ----------


def update_rain(rain: pd.DataFrame, districts, until: Month, fetch: Callable[[int, int], Path | None]):
    """Append every CHIRPS month after the stored ones until the first unpublished month. Returns (table, months)."""
    frames, added = [], []
    for year, month in months_after(last_month(rain), until):
        path = fetch(year, month)
        if path is None:
            break
        frames.append(average_chirps(path, districts))
        added.append((year, month))
    new = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=RAIN_COLUMNS)
    return append_months(rain, new), added


def update_era5(era5: pd.DataFrame, districts, until: Month, fetch: Callable[[list[Month]], Path]):
    """Re-fetch the last ERA5_REFETCH stored months plus later ones up to `until`. Returns (table, months, replaced)."""
    stored = sorted(set(zip(era5["year"].astype(int), era5["month"].astype(int))))
    replaced = stored[-ERA5_REFETCH:]
    wanted = replaced + months_after(stored[-1], until)
    new = average_era5land(fetch(wanted), districts, wanted)
    got = set(zip(new["year"], new["month"]))
    missing = [m for m in replaced if m not in got]
    if missing:
        raise ValueError(f"CDS returned no data for stored month {missing[0][0]}-{missing[0][1]:02d}")
    # Keep the contiguous run from the first re-fetched month; anything after a gap is not stored.
    kept = []
    for month in wanted:
        if month not in got:
            break
        kept.append(month)
    new = new[[m in set(kept) for m in zip(new["year"], new["month"])]]
    table = append_months(era5, new, replace_from=replaced[0])
    return table.sort_values(["district", "year", "month"], ignore_index=True), kept, replaced


def update_cci(cci: pd.DataFrame, districts, until: Month, fetch: Callable[[list[Month]], list[Path]]):
    """Append the CCI months after the stored ones up to `until`, stopping at the first unpublished one.

    ICDR months are not revised, so stored months are kept. Returns (table, months added).
    """
    wanted = months_after(last_month(cci), until)
    if not wanted:
        return cci, []
    new = district_cci_sm.average_files(fetch(wanted), districts)
    got = set(zip(new["year"].astype(int), new["month"].astype(int)))
    added = []
    for month in wanted:
        if month not in got:
            break
        added.append(month)
    new = new[[m in set(added) for m in zip(new["year"].astype(int), new["month"].astype(int))]]
    table = append_months(cci, new)
    return table.sort_values(["district", "year", "month"], ignore_index=True), added


def update_seas5(seas5: pd.DataFrame, districts, now: pd.Timestamp, fetch: Callable[[str, list[int]], Path]):
    """Add every released SEAS5 forecast not yet stored, for the seasons whose forest uses it.

    Stored forecasts are kept. Returns (table, (season, year) pairs added).
    Raises ValueError when a new forecast lacks a value for one of the 30 districts.
    """
    seasons = {s for s in district_seas5.START_MONTH if "seas5_rain_anomaly" in random_forest.rf_features(s)}
    stored = district_seas5.stored_pairs(seas5)
    todo = [pair for pair in district_seas5.wanted_pairs(now) if pair[0] in seasons and pair not in stored]
    if not todo:
        return seas5, []
    table, _, _ = district_seas5.update(seas5, districts, todo, fetch)
    for season, year in todo:
        rows = table[(table["season"] == season) & (table["year"] == year) & table["rain_mm"].notna()]
        missing = DISTRICTS - set(rows["district"])
        if missing or len(rows) != len(DISTRICTS):
            raise ValueError(
                f"SEAS5 Season {season} {year}: expected a value for each of the 30 districts, got {len(rows)}"
                + (f" (missing {', '.join(sorted(missing))})" if missing else "")
            )
    return table, todo


def changed_labels(before: pd.DataFrame, after: pd.DataFrame) -> int:
    """Existing (district, season, year) labels whose moderate or severe flag changed."""
    keys = ["district", "season", "year"]
    flags = list(TARGETS.values())
    joined = before[keys + flags].merge(after[keys + flags], on=keys, suffixes=("_before", "_after"))
    changed = np.zeros(len(joined), dtype=bool)
    for flag in flags:
        # Empty labels compare as their own value, so empty -> empty is no change.
        a = joined[f"{flag}_before"].astype("object").fillna("empty")
        b = joined[f"{flag}_after"].astype("object").fillna("empty")
        changed |= (a != b).to_numpy()
    return int(changed.sum())


def _span(months: list[Month]) -> str:
    if not months:
        return "none"
    (y0, m0), (y1, m1) = months[0], months[-1]
    return f"{y0}-{m0:02d}" if months[0] == months[-1] else f"{y0}-{m0:02d} to {y1}-{m1:02d}"


def main() -> int:
    import geopandas as gpd

    until = previous_month(utc_now())
    try:
        client = cds_client()  # before any download, so missing credentials fail fast
        districts = gpd.read_file(BOUNDARIES_FILE)
        rain = pd.read_csv(RAIN_FILE)
        era5 = pd.read_csv(ERA5_FILE)
        cci = pd.read_csv(CCI_SM_FILE)
        seas5 = pd.read_csv(SEAS5_FILE, dtype={"system": str})
        rain_table, rain_added = update_rain(rain, districts, until, lambda y, m: fetch_chirps(y, m))
        era5_table, era5_months, replaced = update_era5(era5, districts, until, lambda months: fetch_era5land(months, client=client))
        cci_table, cci_added = update_cci(cci, districts, until, lambda months: district_cci_sm.fetch_cci(months, client=client))
        seas5_table, seas5_added = update_seas5(
            seas5,
            districts,
            pd.Timestamp(utc_now().replace(tzinfo=None)),
            lambda season, years: district_seas5.fetch_seas5(season, years, client=client),
        )
    except (OSError, ValueError, KeyError) as error:
        print(f"refresh: failed: {error}", file=sys.stderr)
        return 1

    try:
        write_table(rain_table, RAIN_FILE, 3)
        write_table(era5_table, ERA5_FILE, 4)
        write_table(cci_table, CCI_SM_FILE, 4)
        write_table(seas5_table, SEAS5_FILE, 4)
    except OSError as error:
        print(f"refresh: failed: {error}", file=sys.stderr)
        return 1
    print(f"CHIRPS v3: added {_span(rain_added)}; table ends {_span([last_month(rain_table)])}")
    print(
        f"ERA5-Land: re-fetched {_span(replaced)}, added {_span([m for m in era5_months if m not in replaced])}; "
        f"table ends {_span([last_month(era5_table)])}"
    )
    print(f"ESA CCI soil moisture: added {_span(cci_added)}; table ends {_span([last_month(cci_table)])}")
    added = ", ".join(f"{season} {year}" for season, year in seas5_added) or "none"
    print(f"ECMWF SEAS5 forecasts: added {added}")

    if climate_indices.main() != 0:
        print("refresh: failed: climate indices", file=sys.stderr)
        return 1
    before = read_labels(LABELS_OUT)
    if drought_labels.main() != 0:
        print("refresh: failed: drought labels", file=sys.stderr)
        return 1
    after = read_labels(LABELS_OUT)
    print(f"Existing labels with a changed moderate or severe flag: {changed_labels(before, after)} of {len(before)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
