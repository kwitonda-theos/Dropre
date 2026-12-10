#!/usr/bin/env python3
"""Average ERA5-Land monthly grids to Rwanda's districts and derive humidity.

Reads the NetCDF files made by download_era5land.py and writes one CSV row per
district per month with:
  temp_c          2 m temperature (deg C)
  dewpoint_c      2 m dewpoint (deg C)
  rh_pct          relative humidity (%), from temperature and dewpoint
  vpd_kpa         vapour pressure deficit (kPa), from temperature and dewpoint
  soil_m3_l1      soil moisture, layer 1 (0-7 cm), m3/m3
  soil_m3_l2      soil moisture, layer 2 (7-28 cm), m3/m3
  valid_fraction_air, valid_fraction_soil   share of the district with valid data
                  (soil moisture is missing over lakes such as Lake Kivu)

Humidity and VPD are worked out cell by cell and then averaged to districts.
They use MONTHLY MEAN temperature and dewpoint, so they miss the daily cycle:
rh_pct runs higher and vpd_kpa much lower than daytime conditions. Use them as
anomalies against each district's own history, not as absolute values.

District weights are the same as in district_rainfall.py (fraction of each cell
inside the district, optionally times cropland), and this script imports that
file, so keep the two scripts in the same folder.

Needs: numpy, xarray, netCDF4, geopandas, rasterio
       pip install xarray netCDF4 geopandas rasterio

Example
    python district_era5land.py \
        --nc-dir data/raw/era5land/monthly \
        --districts data/boundaries/geoBoundaries-RWA-ADM2.geojson \
        --out data/processed/era5land_district_monthly.csv
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data.district_rainfall as dr  # noqa: E402  (same folder: weights and averaging helpers)

# short names used inside CDS NetCDF files
VAR_T, VAR_TD, VAR_SM1, VAR_SM2 = "t2m", "d2m", "swvl1", "swvl2"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NC_DIR = PROJECT_ROOT / "data" / "raw" / "era5land" / "monthly"
DEFAULT_DISTRICTS = PROJECT_ROOT / "data" / "boundaries" / "geoBoundaries-RWA-ADM2.geojson"


# ---------- numeric core (tested without any geospatial libraries) ----------

def sat_vapour_pressure_kpa(t_k):
    """Saturation vapour pressure over water in kPa (Tetens/Buck form as used in ECMWF's IFS)."""
    t_k = np.asarray(t_k, dtype="float64")
    return 0.61121 * np.exp(17.502 * (t_k - 273.16) / (t_k - 32.19))


def derive_humidity(t_k, td_k):
    """Return (relative humidity %, vapour pressure deficit kPa) from temperature and dewpoint in K."""
    es = sat_vapour_pressure_kpa(t_k)
    ea = sat_vapour_pressure_kpa(td_k)
    rh = np.clip(100.0 * ea / es, 0.0, 100.0)
    vpd = np.clip(es - ea, 0.0, None)
    return rh, vpd


def grid_from_coords(lats, lons):
    """Return (flip_lat, transform_args, shape) for a regular lat/lon grid.

    transform_args = (cell_width, west_edge, cell_height, north_edge), for an image with north at the top.
    flip_lat says the data must be flipped along latitude to put north first.
    """
    lats = np.asarray(lats, dtype="float64")
    lons = np.asarray(lons, dtype="float64")
    if lons.size < 2 or lats.size < 2:
        raise ValueError("grid needs at least 2 cells in each direction")
    dx = float(np.abs(np.diff(lons)).mean())
    dy = float(np.abs(np.diff(lats)).mean())
    flip = bool(lats[0] < lats[-1])
    return flip, (dx, float(lons.min() - dx / 2), dy, float(lats.max() + dy / 2)), (lats.size, lons.size)


def months_from_times(times):
    """Return (years, months) integer arrays from datetime64 values."""
    t = np.asarray(times).astype("datetime64[M]")
    years = t.astype("datetime64[Y]").astype(int) + 1970
    months = t.astype(int) % 12 + 1
    return years, months


# ---------- reading the files (needs xarray) ----------

def find_name(names, options):
    for o in options:
        if o in names:
            return o
    return None


def read_file(path):
    """Return dict with times, lats, lons and fields {name: array(time, lat, lon)} for one NetCDF file."""
    import xarray as xr

    ds = xr.open_dataset(path)
    try:
        tname = find_name(ds.coords, ["valid_time", "time"]) or find_name(ds.dims, ["valid_time", "time"])
        latname = find_name(ds.coords, ["latitude", "lat"])
        lonname = find_name(ds.coords, ["longitude", "lon"])
        if not (tname and latname and lonname):
            sys.exit(f"{path.name}: could not find time/latitude/longitude. Found: {list(ds.coords)}")
        fields = {}
        for key in (VAR_T, VAR_TD, VAR_SM1, VAR_SM2):
            if key in ds.data_vars:
                da = ds[key]
                extra = [d for d in da.dims if d not in (tname, latname, lonname)]
                for d in extra:  # e.g. a length-1 'number' or 'expver' dimension
                    da = da.isel({d: 0})
                da = da.transpose(tname, latname, lonname)
                fields[key] = da.values.astype("float64")
        if VAR_T not in fields or VAR_TD not in fields:
            sys.exit(f"{path.name}: needs {VAR_T} and {VAR_TD}. Variables found: {list(ds.data_vars)}")
        times = ds[tname].values
        if np.ndim(times) == 0:
            times = np.array([times])
            fields = {k: v.reshape((1,) + v.shape[-2:]) for k, v in fields.items()}
        return {"times": times, "lats": ds[latname].values, "lons": ds[lonname].values, "fields": fields}
    finally:
        ds.close()


def rows_for_month(fields, i, weights):
    """District means for time index i. Returns dict of column -> arrays over districts."""
    t_k, td_k = fields[VAR_T][i], fields[VAR_TD][i]
    rh, vpd = derive_humidity(t_k, td_k)
    out = {}
    air_frac = None
    for col, arr in (("temp_c", t_k - 273.15), ("dewpoint_c", td_k - 273.15), ("rh_pct", rh), ("vpd_kpa", vpd)):
        m, f = dr.district_means(arr, weights, None)
        out[col] = m
        air_frac = f if air_frac is None else np.minimum(air_frac, f)
    out["valid_fraction_air"] = air_frac
    soil_frac = None
    for col, key in (("soil_m3_l1", VAR_SM1), ("soil_m3_l2", VAR_SM2)):
        if key in fields:
            m, f = dr.district_means(fields[key][i], weights, None)
            out[col] = m
            soil_frac = f if soil_frac is None else np.minimum(soil_frac, f)
        else:
            out[col] = np.full(weights.shape[0], np.nan)
    out["valid_fraction_soil"] = soil_frac if soil_frac is not None else np.zeros(weights.shape[0])
    return out


COLUMNS = ["temp_c", "dewpoint_c", "rh_pct", "vpd_kpa", "soil_m3_l1", "soil_m3_l2",
           "valid_fraction_air", "valid_fraction_soil"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nc-dir", default=DEFAULT_NC_DIR,
                    help=f"folder with the downloaded .nc files (default: {DEFAULT_NC_DIR})")
    ap.add_argument("--districts", default=DEFAULT_DISTRICTS,
                    help=f"district boundaries (GeoJSON or shapefile; default: {DEFAULT_DISTRICTS})")
    ap.add_argument("--out", default="data/processed/era5land_district_monthly.csv")
    ap.add_argument("--name-field", default=None, help="column holding district names")
    ap.add_argument("--weights", default=None, help="optional cropland fraction raster")
    ap.add_argument("--expect-districts", type=int, default=30)
    args = ap.parse_args()

    try:
        import geopandas as gpd
        import xarray  # noqa: F401
    except ImportError as e:
        sys.exit(f"Missing package: {e.name}. Run: pip install xarray netCDF4 geopandas rasterio")
    from affine import Affine

    files = sorted(Path(args.nc_dir).glob("*.nc"))
    if not files:
        sys.exit(f"No .nc files in {args.nc_dir}")

    gdf = gpd.read_file(args.districts)
    name_field = dr.pick_name_field(gdf, args.name_field)
    if len(gdf) != args.expect_districts:
        print(f"Warning: found {len(gdf)} districts, expected {args.expect_districts}.")

    first = read_file(files[0])
    flip, (dx, west, dy, north), shape = grid_from_coords(first["lats"], first["lons"])
    transform = Affine(dx, 0, west, 0, -dy, north)
    names, weights = dr.build_weights(gdf, transform, shape, "EPSG:4326", name_field, args.weights)
    empty = [n for n, w in zip(names, weights) if w.sum() == 0]
    if empty:
        sys.exit(f"These districts do not overlap the ERA5-Land grid (check the download box): {empty}")
    print(f"{len(names)} districts on a {shape[0]} x {shape[1]} grid of {dx:.2f} degree cells.")

    seen, records = set(), []
    for p in files:
        data = first if p == files[0] else read_file(p)
        if data is not first:
            f2, _, s2 = grid_from_coords(data["lats"], data["lons"])
            if s2 != shape:
                sys.exit(f"{p.name} is on a different grid from {files[0].name}. Download all files with the same --area.")
        fields = {k: (v[:, ::-1, :] if flip else v) for k, v in data["fields"].items()}
        years, months = months_from_times(data["times"])
        for i, (y, m) in enumerate(zip(years, months)):
            if (int(y), int(m)) in seen:
                continue  # overlapping files: keep the first copy of a month
            seen.add((int(y), int(m)))
            cols = rows_for_month(fields, i, weights)
            for d, name in enumerate(names):
                records.append([name, int(y), int(m)] + [cols[c][d] for c in COLUMNS])

    records.sort(key=lambda r: (r[0], r[1], r[2]))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["district", "year", "month"] + COLUMNS)
        for r in records:
            w.writerow(r[:3] + ["" if np.isnan(v) else f"{v:.4f}" for v in r[3:]])
    print(f"Wrote {len(records)} rows ({len(seen)} months) to {args.out}")


if __name__ == "__main__":
    main()
