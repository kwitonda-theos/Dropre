"""ECMWF SEAS5 seasonal rainfall forecasts summed over each rain season and averaged to Rwanda's districts.

Source: Copernicus CDS dataset `seasonal-monthly-single-levels` ("Seasonal
forecast monthly statistics on single levels", DOI 10.24381/cds.68dd14c3,
licence CC-BY-4.0 plus the C3S "additional licence to use non European
contributions"). Cite as: Copernicus Climate Change Service, Climate Data Store
(2018): Seasonal forecast monthly statistics on single levels. DOI
10.24381/cds.68dd14c3. ECMWF SEAS5 model.

The request (checked against the CDS form and constraints on 2026-12-17):

    originating_centre  ecmwf
    system              51          (see SYSTEM)
    variable            total_precipitation
    product_type        monthly_mean  (one monthly mean per ensemble member)
    year                the forecast start years
    month               08 (Season A) or 02 (Season B), the start month
    leadtime_month      lead 1 is the start month itself: 2-5 for an August
                        start (September to December), 2-4 for a February start
                        (March to May)
    area                N 0, W 28, S -4, E 32 (Rwanda plus a margin)
    data_format         netcdf

System: CDS offers ECMWF system 5 for 1981-2022 and system 51 for every start
from 1981 to the present. System 51 is the same SEAS5 model runs reprocessed
after ECMWF's 2022 HPC move (only the interpolation changed), so one system,
51, is used for every year and the table stays homogeneous.

Product: `ensemble_mean` is offered only from 2017 (real-time forecasts), not
for the 1981-2016 hindcasts, so `monthly_mean` is requested in every year and
the members are averaged here. Hindcasts (1981-2016) have 25 members, the
real-time forecasts (2017 on) 51. The ensemble mean keeps both periods
comparable; no bias correction is applied. The hindcasts were run after the
fact with the same model, which is the standard way to evaluate a seasonal
system.

Variable: `tprate`, the mean total precipitation rate over the month in m/s. It
becomes mm per month by multiplying by the seconds in that month and by 1000.
The grid is 1 degree (the request returns 4 x 4 cells centred on half degrees),
so several districts share a cell; the cell weights (the fraction of each cell
inside the district, measured on a grid SUBDIVIDE times finer so that small
districts such as Kicukiro are not missed) still give every district a value.

Release date: the CDS dataset page says ECMWF real-time forecasts are released
on the 6th of the start month at 12 UTC; older C3S documentation says the 13th
at 12 UTC. The later date is used: a start is known on the 14th
(`features.forecast_known_at`), well before the issue dates at the end of
August and February.

Writes `data/processed/seas5_district_season.csv`:
`district, season, year, start_month, rain_mm, system`.

Run from `pipeline/`:  python -m dropre_pipeline.district_seas5
It downloads every (season, year) from 1981 whose start has been released and
is not yet in the table, adds them, and prints the year range and any gaps.
"""

import calendar
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from dropre_pipeline import district_era5land, district_rainfall, refresh
from dropre_pipeline.drought_labels import SEASONS
from dropre_pipeline.features import SEAS5_START_MONTH, forecast_known_at
from dropre_pipeline.paths import BOUNDARIES_FILE, SEAS5_DIR, SEAS5_FILE

DATASET = "seasonal-monthly-single-levels"
SYSTEM = "51"
FIRST_YEAR = 1981
# Season -> calendar month the forecast used for it starts in.
START_MONTH: dict[str, int] = SEAS5_START_MONTH
AREA = [0, 28, -4, 32]  # N, W, S, E
YEARS_PER_REQUEST = 10
# Each 1-degree cell is split SUBDIVIDE x SUBDIVIDE before the shared weighting
# (which itself oversamples 10 x 10): at 1 degree alone, small districts such as
# Kicukiro contain no sample point and would get no weight.
SUBDIVIDE = 20
COLUMNS = ["district", "season", "year", "start_month", "rain_mm", "system"]
MANIFEST = ["file", "season", "years", "system", "product_type", "retrieved_utc"]

Pair = tuple[str, int]


# ---------- seasons and requests ----------


def rain_months(season: str) -> list[int]:
    """Calendar months of the season's rain window (as in drought_labels.SEASONS)."""
    end, n = SEASONS[season]
    return [(end - n + i) % 12 + 1 for i in range(n)]


def lead_months(season: str) -> list[int]:
    """SEAS5 lead months covering the rain window; lead 1 is the start month."""
    return [(month - START_MONTH[season]) % 12 + 1 for month in rain_months(season)]


def release_date(season: str, year: int) -> pd.Timestamp:
    """When the forecast used for `season` of `year` is known."""
    return forecast_known_at(pd.Timestamp(year, START_MONTH[season], 1))


def seas5_request(season: str, years: list[int]) -> dict:
    return {
        "originating_centre": "ecmwf",
        "system": SYSTEM,
        "variable": ["total_precipitation"],
        "product_type": ["monthly_mean"],
        "year": [str(y) for y in sorted(years)],
        "month": [f"{START_MONTH[season]:02d}"],
        "leadtime_month": [str(lead) for lead in lead_months(season)],
        "data_format": "netcdf",
        "area": list(AREA),
    }


def wanted_pairs(now: pd.Timestamp) -> list[Pair]:
    """Every (season, year) from FIRST_YEAR whose forecast is released by `now`."""
    return [
        (season, year)
        for season in START_MONTH
        for year in range(FIRST_YEAR, now.year + 1)
        if release_date(season, year) <= now
    ]


def stored_pairs(table: pd.DataFrame) -> set[Pair]:
    return {(str(s), int(y)) for s, y in zip(table["season"], table["year"])}


def request_batches(pairs: list[Pair]) -> list[tuple[str, list[int]]]:
    """(season, years) requests of at most YEARS_PER_REQUEST consecutive-block years."""
    batches: dict[tuple[str, int], list[int]] = {}
    for season, year in sorted(set(pairs)):
        batches.setdefault((season, (year - FIRST_YEAR) // YEARS_PER_REQUEST), []).append(year)
    return [(season, years) for (season, _), years in batches.items()]


def fetch_seas5(season: str, years: list[int], raw_dir: Path = SEAS5_DIR, client=None) -> Path:
    """Download one (season, years) request as NetCDF into `raw_dir`; adds a manifest row.

    Raises OSError when CDS fails.
    """
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    client = client or refresh.cds_client()
    path = raw_dir / f"seas5_s{SYSTEM}_{season}_{years[0]}-{years[-1]}.nc"
    try:
        client.retrieve(DATASET, seas5_request(season, years), str(path))
    except Exception as error:  # cdsapi raises plain Exceptions and requests errors
        raise OSError(f"CDS {DATASET} Season {season} {years[0]}-{years[-1]}: {error}") from error
    if zipfile.is_zipfile(path):  # CDS zips several NetCDF files; one variable gives one
        with zipfile.ZipFile(path) as bundle:
            members = [m for m in bundle.namelist() if m.endswith(".nc")]
            if len(members) != 1:
                raise OSError(f"{path.name}: expected one NetCDF file, found {members}")
            data = bundle.read(members[0])
        path.write_bytes(data)
    refresh.append_manifest(
        raw_dir / "manifest.csv",
        MANIFEST,
        {
            "file": path.name,
            "season": season,
            "years": f"{years[0]}-{years[-1]}",
            "system": SYSTEM,
            "product_type": "monthly_mean",
            "retrieved_utc": f"{refresh.utc_now():%Y-%m-%dT%H:%M:%SZ}",
        },
    )
    return path


# ---------- numeric core ----------


def seconds_in_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1] * 86400


def rate_to_mm(rate_m_s: np.ndarray, year: int, month: int) -> np.ndarray:
    """Mean precipitation rate (m/s) over a month -> that month's total (mm)."""
    return np.asarray(rate_m_s, dtype="float64") * seconds_in_month(year, month) * 1000.0


def season_total_mm(rates: dict[int, np.ndarray], season: str, year: int) -> np.ndarray:
    """Season total (mm) from {lead month: ensemble-mean rate grid (m/s)} for a start in `year`.

    Raises ValueError when a lead month of the rain window is missing.
    """
    missing = [lead for lead in lead_months(season) if lead not in rates]
    if missing:
        raise ValueError(f"Season {season} {year}: lead months {missing} missing")
    total = None
    for month, lead in zip(rain_months(season), lead_months(season)):
        calendar_year = year + (START_MONTH[season] + lead - 2) // 12
        part = rate_to_mm(rates[lead], calendar_year, month)
        total = part if total is None else total + part
    return total


def district_rows(total: np.ndarray, weights: np.ndarray, names: list[str], season: str, year: int) -> pd.DataFrame:
    """One row per district for one season's total grid."""
    means, _ = district_rainfall.district_means(total, weights)
    return pd.DataFrame(
        {
            "district": names,
            "season": season,
            "year": year,
            "start_month": START_MONTH[season],
            "rain_mm": means,
            "system": SYSTEM,
        }
    )[COLUMNS]


def coarse_weights(districts, transform, shape: tuple[int, int], name_field: str = "shapeName"):
    """(names, weights) on the coarse grid, measured on a SUBDIVIDE-times finer grid and summed back."""
    from affine import Affine

    h, w = shape
    names, fine = district_rainfall.build_weights(
        districts, transform * Affine.scale(1.0 / SUBDIVIDE), (h * SUBDIVIDE, w * SUBDIVIDE), "EPSG:4326", name_field
    )
    return names, np.stack([district_rainfall.block_mean(layer, SUBDIVIDE) for layer in fine])


def check_weights(names: list[str], weights: np.ndarray) -> int:
    """Raise if a district gets no grid weight; return how many cells cover the districts."""
    empty = [name for name, layer in zip(names, weights) if not layer.sum() > 0]
    if empty:
        raise ValueError(f"no SEAS5 grid cell covers {', '.join(empty)}")
    return int((weights.sum(axis=0) > 0).sum())


# ---------- files ----------


def _dim(da, *names: str) -> str:
    for name in names:
        if name in da.dims:
            return name
    raise KeyError(f"none of {names} in the SEAS5 file's dimensions {da.dims}")


def read_file(path: Path) -> tuple[np.ndarray, np.ndarray, dict[int, dict[int, np.ndarray]], dict[int, int]]:
    """(lats, lons, {start year: {lead: ensemble-mean rate grid}}, {start year: members}) of one file."""
    import xarray as xr

    with xr.open_dataset(path) as ds:
        da = ds["tprate"]
        member = _dim(da, "number")
        start = _dim(da, "forecast_reference_time", "time")
        lead = _dim(da, "forecastMonth", "leadtime_month")
        lat, lon = _dim(da, "latitude", "lat"), _dim(da, "longitude", "lon")
        da = da.transpose(start, lead, member, lat, lon)
        values = da.values.astype("float64")
        starts = pd.to_datetime(da[start].values)
        leads = [int(v) for v in da[lead].values]
        rates, members = {}, {}
        for i, when in enumerate(starts):
            present = np.isfinite(values[i]).any(axis=(0, 2, 3))
            members[int(when.year)] = int(present.sum())
            with np.errstate(invalid="ignore"):
                mean = np.nanmean(values[i][:, present], axis=1)
            rates[int(when.year)] = {lead_month: mean[j] for j, lead_month in enumerate(leads)}
        return da[lat].values, da[lon].values, rates, members


def average_file(path: Path, season: str, districts, name_field: str = "shapeName"):
    """(district table, {year: members}, cells covering the districts) for one downloaded file."""
    from affine import Affine

    lats, lons, rates, members = read_file(path)
    flip, (dx, west, dy, north), shape = district_era5land.grid_from_coords(lats, lons)
    names, weights = coarse_weights(districts, Affine(dx, 0, west, 0, -dy, north), shape, name_field)
    cells = check_weights(names, weights)
    frames = []
    for year in sorted(rates):
        total = season_total_mm(rates[year], season, year)
        frames.append(district_rows(total[::-1, :] if flip else total, weights, names, season, year))
    return pd.concat(frames, ignore_index=True), members, cells


def add_rows(table: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """`table` plus `new`, one row per district, season and year (new rows win)."""
    out = pd.concat([table, new], ignore_index=True).drop_duplicates(["district", "season", "year"], keep="last")
    return out.sort_values(["season", "year", "district"], ignore_index=True)[COLUMNS]


def read_table(path: Path = SEAS5_FILE) -> pd.DataFrame:
    if not Path(path).exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(path, dtype={"system": str})


def update(table: pd.DataFrame, districts, pairs: list[Pair], fetch) -> tuple[pd.DataFrame, dict[int, int], int]:
    """Download and add `pairs`; `fetch(season, years)` returns a NetCDF path.

    Returns (table, {year: members}, cells covering the districts; 0 when nothing was fetched).
    """
    frames, members, cells = [], {}, 0
    for season, years in request_batches(pairs):
        new, got, cells = average_file(fetch(season, years), season, districts)
        frames.append(new[new["year"].isin(years)])
        members.update({(season, y): n for y, n in got.items()})
    if frames:
        table = add_rows(table, pd.concat(frames, ignore_index=True))
    return table, members, cells


def missing_pairs(table: pd.DataFrame, now: pd.Timestamp, n_districts: int) -> list[Pair]:
    """Released (season, year) pairs without a value for every district."""
    filled = table[table["rain_mm"].notna()].groupby(["season", "year"])["district"].nunique()
    complete = {(str(s), int(y)) for (s, y), n in filled.items() if n == n_districts}
    return [pair for pair in wanted_pairs(now) if pair not in complete]


# ---------- command ----------


def main() -> int:
    import geopandas as gpd

    try:
        now = pd.Timestamp(refresh.utc_now().replace(tzinfo=None))
        districts = gpd.read_file(BOUNDARIES_FILE)
        table = read_table()
        todo = sorted(set(wanted_pairs(now)) - stored_pairs(table))
        if todo:
            print(f"Downloading {len(todo)} season forecasts in {len(request_batches(todo))} requests")
            client = refresh.cds_client()
            table, members, cells = update(
                table, districts, todo, lambda season, years: fetch_seas5(season, years, client=client)
            )
            print(f"  {cells} grid cells cover the districts")
            sizes = sorted(set(members.values()))
            for size in sizes:
                years = sorted(y for (_, y), n in members.items() if n == size)
                print(f"  {size} members: {years[0]}-{years[-1]}")
        if table.empty:
            raise ValueError("no SEAS5 forecasts")
        refresh.write_table(table, SEAS5_FILE, decimals=4)
    except (OSError, ValueError, KeyError) as error:
        print(f"district_seas5: failed: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {len(table)} rows ({table['district'].nunique()} districts) to {SEAS5_FILE}")
    for season, rows in table.groupby("season"):
        print(f"  Season {season}: {rows['year'].min()} to {rows['year'].max()}")
    gaps = missing_pairs(table, now, districts["shapeName"].nunique())
    print(f"Missing (season, year): {', '.join(f'{s} {y}' for s, y in gaps) if gaps else 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
