#!/usr/bin/env python3
"""Average CHIRPS rainfall grids to Rwanda's districts.

Reads every GeoTIFF in a folder (for example the cropped files made by
download_chirps3.py) and writes one CSV row per district per file.

Each district's value is a weighted mean of the grid cells it covers. A cell's
weight is the fraction of the cell inside the district, so small districts
that cover only a few 5 km cells are still handled. An optional cropland raster
multiplies those weights, so farmland counts for more than forest or lakes.

Needs: numpy, geopandas, rasterio  (pip install geopandas rasterio)

Example, from pipeline/
    python -m dropre_pipeline.district_rainfall \
        --rasters ../data/raw/chirps3/monthly \
        --districts ../data/boundaries/geoBoundaries-RWA-ADM2.geojson \
        --out ../data/processed/rainfall_district.csv

Optional cropland weights (any cropland-fraction raster, e.g. made from ESA
WorldCover): add  --weights data/static/cropland_fraction.tif

Output columns: district, year, month, sub, file, rain_mm, valid_fraction
  sub            dekad or pentad number when the file name has one, else blank
  valid_fraction share of the district's weight that had valid data (1.0 = all)
"""
import argparse
import csv
import re
import sys
from pathlib import Path

import numpy as np

from dropre_pipeline.paths import PROCESSED_DIR

NAME_FIELDS = ["shapeName", "ADM2_EN", "ADM2_NAME", "NAME_2", "district", "District", "name", "NAME"]
DEFAULT_DATE_REGEX = (
    r"(?<!\d)(?P<year>(?:19|20)\d{2})[._-](?P<month>\d{2})(?:[._-](?P<sub>\d{1,2}))?(?!\d)"
)
OVERSAMPLE = 10  # each grid cell is split 10 x 10 to measure how much of it lies in a district


# ---------- numeric core (no geospatial libraries needed; tested separately) ----------

def block_mean(fine, factor):
    """Average a fine grid back to the coarse grid: fraction of each coarse cell that is 1."""
    h, w = fine.shape
    if h % factor or w % factor:
        raise ValueError("fine grid size must be a multiple of the factor")
    return fine.reshape(h // factor, factor, w // factor, factor).mean(axis=(1, 3))


def district_means(arr, weights, nodata=None):
    """Weighted mean of `arr` for each district.

    arr      2-D array of rainfall
    weights  3-D array (districts, rows, cols) of cell weights
    nodata   value that marks missing cells (NaN is always treated as missing)

    Returns (means, valid_fraction), one value per district. A district with no valid
    cells gets NaN and 0.0.
    """
    arr = np.asarray(arr, dtype="float64")
    valid = np.isfinite(arr)
    if nodata is not None:
        valid &= arr != nodata
    # CHIRPS marks missing data with -9999; treat any big negative as missing too
    valid &= arr > -9000
    vals = np.where(valid, arr, 0.0)
    numer = np.einsum("dhw,hw->d", weights, vals)
    denom = np.einsum("dhw,hw->d", weights, valid.astype("float64"))
    total = weights.sum(axis=(1, 2))
    with np.errstate(divide="ignore", invalid="ignore"):
        means = np.where(denom > 0, numer / denom, np.nan)
        frac = np.where(total > 0, denom / total, 0.0)
    return means, frac


def parse_date(name, regex):
    """Return (year, month, sub) from a file name, or None if it does not match."""
    m = re.search(regex, name)
    if not m:
        return None
    sub = m.groupdict().get("sub")
    return int(m.group("year")), int(m.group("month")), int(sub) if sub else ""


# ---------- geospatial parts (need geopandas and rasterio) ----------

def pick_name_field(gdf, requested):
    if requested:
        if requested not in gdf.columns:
            sys.exit(f"--name-field {requested!r} not found. Columns: {list(gdf.columns)}")
        return requested
    for c in NAME_FIELDS:
        if c in gdf.columns:
            return c
    sys.exit(f"Could not find a district name column. Columns: {list(gdf.columns)}. Use --name-field.")


def build_weights(gdf, transform, shape, crs, name_field, cropland_path=None):
    """Return (names, weights[districts, rows, cols]) for the raster grid."""
    import rasterio
    from affine import Affine
    from rasterio.features import rasterize
    from rasterio.warp import Resampling, reproject

    gdf = gdf.to_crs(crs)
    h, w = shape
    fine_transform = transform * Affine.scale(1.0 / OVERSAMPLE)

    crop = None
    if cropland_path:
        with rasterio.open(cropland_path) as src:
            crop = np.zeros(shape, dtype="float32")
            reproject(
                source=rasterio.band(src, 1),
                destination=crop,
                dst_transform=transform,
                dst_crs=crs,
                resampling=Resampling.average,
            )
        crop = np.clip(crop, 0, None)
        if crop.max() > 1.5:  # percent rather than fraction
            crop = crop / 100.0

    names, layers = [], []
    for _, row in gdf.iterrows():
        fine = rasterize(
            [(row.geometry, 1)],
            out_shape=(h * OVERSAMPLE, w * OVERSAMPLE),
            transform=fine_transform,
            fill=0,
            dtype="uint8",
        )
        cover = block_mean(fine.astype("float64"), OVERSAMPLE)
        if crop is not None:
            cropped = cover * crop
            # if a district has no cropland at all in this grid, fall back to plain coverage
            cover = cropped if cropped.sum() > 0 else cover
        names.append(str(row[name_field]))
        layers.append(cover)
    return names, np.stack(layers)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rasters", required=True, help="folder of GeoTIFF rainfall files")
    ap.add_argument("--districts", required=True, help="district boundaries (GeoJSON or shapefile)")
    ap.add_argument("--out", default=str(PROCESSED_DIR / "rainfall_district.csv"))
    ap.add_argument("--name-field", default=None, help="column holding district names")
    ap.add_argument("--weights", default=None, help="optional cropland fraction raster")
    ap.add_argument("--date-regex", default=DEFAULT_DATE_REGEX,
                    help="regex with named groups year, month and optional sub")
    ap.add_argument("--expect-districts", type=int, default=30)
    args = ap.parse_args()

    import geopandas as gpd
    import rasterio

    files = sorted(p for p in Path(args.rasters).rglob("*") if p.suffix.lower() in (".tif", ".tiff"))
    if not files:
        sys.exit(f"No .tif files found in {args.rasters}")

    gdf = gpd.read_file(args.districts)
    name_field = pick_name_field(gdf, args.name_field)
    if len(gdf) != args.expect_districts:
        print(f"Warning: found {len(gdf)} districts, expected {args.expect_districts}. "
              f"Check the boundary file.")

    with rasterio.open(files[0]) as ref:
        transform, shape, crs, nodata = ref.transform, (ref.height, ref.width), ref.crs, ref.nodata
    names, weights = build_weights(gdf, transform, shape, crs, name_field, args.weights)

    # a district with no overlap with the grid would be silently empty, so say so
    empty = [n for n, w in zip(names, weights) if w.sum() == 0]
    if empty:
        sys.exit(f"These districts do not overlap the raster (check the crop box and CRS): {empty}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    rows, skipped = 0, []
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["district", "year", "month", "sub", "file", "rain_mm", "valid_fraction"])
        for p in files:
            date = parse_date(p.name, args.date_regex)
            if date is None:
                skipped.append(p.name)
                continue
            with rasterio.open(p) as src:
                if (src.height, src.width) != shape or src.transform != transform:
                    sys.exit(f"{p.name} is on a different grid from {files[0].name}. "
                             f"Crop all files with the same box.")
                arr = src.read(1).astype("float64")
                nd = src.nodata if src.nodata is not None else nodata
            means, frac = district_means(arr, weights, nd)
            for name, m, fr in zip(names, means, frac):
                w.writerow([name, date[0], date[1], date[2], p.name,
                            "" if np.isnan(m) else f"{m:.3f}", f"{fr:.3f}"])
                rows += 1

    print(f"Wrote {rows} rows for {len(names)} districts to {args.out}")
    if skipped:
        print(f"Skipped {len(skipped)} files whose names had no year and month, e.g. {skipped[:3]}")


if __name__ == "__main__":
    main()
