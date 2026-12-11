"""Monthly SPI/SPEI and seasonal drought labels for Rwanda's 30 districts.

Reads the processed rainfall (CHIRPS v3) and ERA5-Land district tables, merges
them, adds Thornthwaite potential evaporation, computes SPI and SPEI at 1, 3, 4,
6 and 12 months, and labels Season A (Sep-Dec rains) and Season B (Mar-May
rains) per district and year. Writes three CSVs to `data/processed/`.

Run from `pipeline/`:  python -m dropre_pipeline.drought_labels
"""

import json
import os
import sys
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import special, stats

from dropre_pipeline.paths import BOUNDARIES_FILE, EVENTS_FILE, PROCESSED_DIR
from dropre_pipeline.reported_events import apply_check_status, load_events

RAIN_FILE = PROCESSED_DIR / "rainfall_district.csv"
ERA5_FILE = PROCESSED_DIR / "era5land_district_monthly.csv"
CLIMATE_OUT = PROCESSED_DIR / "climate_district_monthly.csv"
STANDARDIZED_OUT = PROCESSED_DIR / "spi_district_monthly.csv"
LABELS_OUT = PROCESSED_DIR / "drought_labels_season.csv"

KEY = ["district", "year", "month"]
SCALES = (1, 3, 4, 6, 12)
MIN_VALUES = 10  # fewer valid years than this for a district and month gives NaN
LIMIT = 3.09  # SPI/SPEI are clipped to +/- this (probability 0.001 in each tail)
# Season -> (last month of the rain window, window length in months).
SEASONS: dict[str, tuple[int, int]] = {"A": (12, 4), "B": (5, 3)}
MODERATE = -1.0
SEVERE = -1.5


# ---------- merge ----------


@dataclass
class MergeReport:
    matched: int
    rain_only: list[tuple[str, int, int]] = field(default_factory=list)
    era5_only: list[tuple[str, int, int]] = field(default_factory=list)


def merge_climate(rain: pd.DataFrame, era5: pd.DataFrame) -> tuple[pd.DataFrame, MergeReport]:
    """Join monthly rainfall and ERA5-Land on district, year and month.

    Only rows present in both tables are kept; the others are listed in the report.
    """
    if "sub" in rain.columns and rain["sub"].notna().any():
        raise ValueError("rainfall table has dekad/pentad rows (non-empty 'sub'); monthly data is needed")
    for name, table in (("rainfall", rain), ("ERA5-Land", era5)):
        duplicated = table.duplicated(KEY)
        if duplicated.any():
            district, year, month = table.loc[duplicated, KEY].iloc[0]
            raise ValueError(f"{name} table has more than one row for {district} {year}-{month:02d}")

    rain = rain[KEY + ["rain_mm", "valid_fraction"]].rename(
        columns={"valid_fraction": "rain_valid_fraction"}
    )
    merged = rain.merge(era5, on=KEY, how="outer", indicator=True)

    def keys(side: str) -> list[tuple[str, int, int]]:
        rows = merged.loc[merged["_merge"] == side, KEY]
        return [(str(d), int(y), int(m)) for d, y, m in rows.itertuples(index=False)]

    report = MergeReport(
        matched=int((merged["_merge"] == "both").sum()),
        rain_only=keys("left_only"),
        era5_only=keys("right_only"),
    )
    merged = merged[merged["_merge"] == "both"].drop(columns="_merge")
    return merged.sort_values(KEY, ignore_index=True), report


# ---------- potential evaporation ----------


def _latitudes(coords: list) -> list[float]:
    if coords and isinstance(coords[0], (int, float)):
        return [float(coords[1])]
    return [lat for part in coords for lat in _latitudes(part)]


def district_latitudes(geojson_path: Path) -> dict[str, float]:
    """Midpoint of each district polygon's lowest and highest latitude, by `shapeName`."""
    with open(geojson_path, encoding="utf-8") as handle:
        data = json.load(handle)
    result: dict[str, float] = {}
    for feature in data["features"]:
        lats = _latitudes(feature["geometry"]["coordinates"])
        result[feature["properties"]["shapeName"]] = (min(lats) + max(lats)) / 2
    return result


def day_length_hours(latitude: float, day_of_year: np.ndarray) -> np.ndarray:
    """Daylight hours (FAO-56 equations 24 and 34)."""
    phi = np.radians(latitude)
    declination = 0.409 * np.sin(2 * np.pi * np.asarray(day_of_year) / 365 - 1.39)
    sunset_angle = np.arccos(np.clip(-np.tan(phi) * np.tan(declination), -1, 1))
    return 24 / np.pi * sunset_angle


def thornthwaite_pet(
    temp_c: np.ndarray, latitude: float, year: np.ndarray, month: np.ndarray
) -> np.ndarray:
    """Monthly potential evaporation (mm) for one district by Thornthwaite (1948).

    The heat index uses the district's mean temperature for each calendar month
    over all the years given.
    """
    temp_c = np.asarray(temp_c, dtype=float)
    month = np.asarray(month, dtype=int)
    year = np.asarray(year, dtype=int)

    normals = pd.Series(temp_c).groupby(month).mean()
    heat_index = float(sum((t / 5) ** 1.514 for t in normals if t > 0))
    exponent = 6.75e-7 * heat_index**3 - 7.71e-5 * heat_index**2 + 1.792e-2 * heat_index + 0.49239

    mid_month = pd.to_datetime({"year": year, "month": month, "day": 15})
    days_in_month = mid_month.dt.days_in_month.to_numpy()
    daylight = day_length_hours(latitude, mid_month.dt.day_of_year.to_numpy())

    warm = np.clip(temp_c, 0, None)
    unadjusted = 16 * (10 * warm / heat_index) ** exponent
    return np.where(temp_c > 0, unadjusted * (daylight / 12) * (days_in_month / 30), 0.0)


def add_pet(merged: pd.DataFrame, latitudes: dict[str, float]) -> pd.Series:
    """`pet_mm` for every row of the merged table."""
    pet = pd.Series(np.nan, index=merged.index, name="pet_mm")
    for district, group in merged.groupby("district", sort=False):
        if district not in latitudes:
            raise ValueError(f"no boundary (latitude) for district {district!r}")
        pet.loc[group.index] = thornthwaite_pet(
            group["temp_c"].to_numpy(), latitudes[district], group["year"].to_numpy(), group["month"].to_numpy()
        )
    return pet


# ---------- SPI and SPEI ----------


def rolling_sum(series: pd.Series, n: int) -> pd.Series:
    """Sum over the last `n` months; NaN unless all `n` months are present."""
    return series.rolling(n, min_periods=n).sum()


def _to_index(probability: np.ndarray) -> np.ndarray:
    return np.clip(stats.norm.ppf(probability), -LIMIT, LIMIT)


def _reference_mask(values: np.ndarray, reference: np.ndarray | None) -> np.ndarray:
    """Valid values to fit on: all of them, or only those where `reference` is True."""
    valid = ~np.isnan(values)
    if reference is None:
        return valid
    reference = np.asarray(reference, dtype=bool)
    if reference.shape != values.shape:
        raise ValueError("reference mask must have the same shape as the values")
    return valid & reference


def spi(values: np.ndarray, reference: np.ndarray | None = None) -> np.ndarray:
    """Standardized Precipitation Index for one calendar month's totals across years.

    Gamma fit (location 0) on the non-zero totals, mixed with the share of zeros.
    The fit uses only the values where `reference` is True (all values when None)
    and is then applied to every value.
    """
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    valid = ~np.isnan(values)
    fit = values[_reference_mask(values, reference)]
    positive = fit[fit > 0]
    if fit.size < MIN_VALUES or positive.size < MIN_VALUES:
        return out
    zero_share = 1 - positive.size / fit.size
    x = values[valid]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            shape, _, scale = stats.gamma.fit(positive, floc=0)
    except (ValueError, RuntimeError, FloatingPointError):
        return out
    if not (np.isfinite(shape) and np.isfinite(scale) and shape > 0 and scale > 0):
        return out
    cdf = np.where(x > 0, stats.gamma.cdf(np.clip(x, 0, None), shape, scale=scale), 0.0)
    out[valid] = _to_index(zero_share + (1 - zero_share) * cdf)
    return out


def spei(values: np.ndarray, reference: np.ndarray | None = None) -> np.ndarray:
    """Standardized Precipitation-Evapotranspiration Index for one calendar month.

    `values` are water balances (rain minus PET). Three-parameter log-logistic in
    its generalized-logistic form (Hosking), fitted by L-moments as in the SPEI
    R package. Unlike the plain log-logistic it also fits balances skewed toward
    dry values, which are common at long scales. The fit uses only the values
    where `reference` is True (all values when None) and is then applied to
    every value.
    """
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    valid = ~np.isnan(values)
    x = np.sort(values[_reference_mask(values, reference)])
    n = x.size
    if n < MIN_VALUES:
        return out
    rank = np.arange(n)
    b0 = x.mean()
    b1 = np.mean(rank / (n - 1) * x)
    b2 = np.mean(rank * (rank - 1) / ((n - 1) * (n - 2)) * x)
    l1, l2, l3 = b0, 2 * b1 - b0, 6 * b2 - 6 * b1 + b0
    if not l2 > 0:
        return out
    k = -l3 / l2
    if abs(k) < 1e-6:
        alpha, xi = l2, l1
    else:
        alpha = l2 * np.sin(k * np.pi) / (k * np.pi)
        xi = l1 - alpha * (1 / k - np.pi / np.sin(k * np.pi))

    z = values[valid]
    if abs(k) < 1e-6:
        y = (z - xi) / alpha
    else:
        inside = 1 - k * (z - xi) / alpha
        # Beyond the distribution's bound: probability 0 (k < 0) or 1 (k > 0).
        y = np.where(inside > 0, -np.log(np.where(inside > 0, inside, 1)) / k, np.sign(k) * np.inf)
    out[valid] = _to_index(special.expit(y))
    return out


def _check_contiguous(group: pd.DataFrame) -> None:
    month_number = group["year"].to_numpy() * 12 + group["month"].to_numpy()
    gaps = np.flatnonzero(np.diff(month_number) != 1)
    if gaps.size:
        row = group.iloc[gaps[0]]
        raise ValueError(
            f"{row['district']}: months are not consecutive after {int(row['year'])}-{int(row['month']):02d}"
        )


def standardized_table(
    merged: pd.DataFrame, reference_years: set[int] | None = None
) -> tuple[pd.DataFrame, int]:
    """SPI and SPEI at every scale for every row, fitted per district and calendar month.

    Fits use only `reference_years` (all years when None) and are applied to every
    row. Returns the table and the number of fits that failed despite enough data.
    """
    out = merged[KEY].copy()
    columns = [f"{kind}_{n}" for kind in ("spi", "spei") for n in SCALES]
    for column in columns:
        out[column] = np.nan
    failed = 0
    for _, group in merged.sort_values(KEY).groupby("district", sort=False):
        _check_contiguous(group)
        rain = group["rain_mm"]
        balance = group["rain_mm"] - group["pet_mm"]
        for n in SCALES:
            rain_sum = rolling_sum(rain, n)
            balance_sum = rolling_sum(balance, n)
            for month in range(1, 13):
                index = group.index[group["month"] == month]
                reference = None
                if reference_years is not None:
                    reference = group.loc[index, "year"].isin(reference_years).to_numpy()
                for kind, totals, func in (("spi", rain_sum, spi), ("spei", balance_sum, spei)):
                    data = totals.loc[index].to_numpy()
                    result = func(data, reference)
                    fit = data if reference is None else data[reference]
                    enough = np.count_nonzero(~np.isnan(fit)) >= MIN_VALUES
                    if kind == "spi":
                        enough = enough and np.count_nonzero(fit > 0) >= MIN_VALUES
                    if enough and np.isnan(result).all():
                        failed += 1
                    out.loc[index, f"{kind}_{n}"] = result
    return out[KEY + columns], failed


# ---------- season labels ----------


def season_labels(standardized: pd.DataFrame) -> pd.DataFrame:
    """One row per district, season and year with SPI, SPEI and the drought flags."""
    frames = []
    for season, (end_month, n) in SEASONS.items():
        rows = standardized[standardized["month"] == end_month]
        frames.append(
            pd.DataFrame(
                {
                    "district": rows["district"],
                    "season": season,
                    "year": rows["year"],
                    "spi": rows[f"spi_{n}"],
                    "spei": rows[f"spei_{n}"],
                }
            )
        )
    labels = pd.concat(frames, ignore_index=True)
    missing = labels["spi"].isna()
    for column, threshold in (("drought_moderate_or_worse", MODERATE), ("drought_severe_or_worse", SEVERE)):
        flag = (labels["spi"] <= threshold).astype("boolean")
        flag[missing] = pd.NA
        labels[column] = flag
    labels["check_status"] = "unchecked"
    return labels.sort_values(["district", "season", "year"], ignore_index=True)


# ---------- command ----------


def _write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    os.close(fd)
    try:
        df.to_csv(tmp_name, index=False, float_format="%.4f")
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _show_keys(label: str, keys: list[tuple[str, int, int]]) -> None:
    if keys:
        shown = ", ".join(f"{d} {y}-{m:02d}" for d, y, m in keys[:10])
        more = f" (and {len(keys) - 10} more)" if len(keys) > 10 else ""
        print(f"  WARNING: {len(keys)} rows only in {label}: {shown}{more}")


def main() -> int:
    try:
        rain = pd.read_csv(RAIN_FILE)
        era5 = pd.read_csv(ERA5_FILE)
        latitudes = district_latitudes(BOUNDARIES_FILE)
        merged, report = merge_climate(rain, era5)
        merged["pet_mm"] = add_pet(merged, latitudes)
        standardized, failed = standardized_table(merged)
        labels = season_labels(standardized)
        if EVENTS_FILE.exists():
            labels = apply_check_status(labels, load_events(EVENTS_FILE))
        else:
            print(f"No reported events at {EVENTS_FILE}; every label stays unchecked")
    except (OSError, ValueError, KeyError) as error:
        print(f"drought labels: failed: {error}", file=sys.stderr)
        return 1

    print(f"Merged {report.matched} matching district-month rows")
    _show_keys("the rainfall table (spelling or year range differs?)", report.rain_only)
    _show_keys("the ERA5-Land table (spelling or year range differs?)", report.era5_only)
    if failed:
        print(f"  WARNING: {failed} SPI/SPEI fits failed; those cells are empty")

    for df, path in ((merged, CLIMATE_OUT), (standardized, STANDARDIZED_OUT), (labels, LABELS_OUT)):
        _write_csv(df, path)
        print(f"Wrote {len(df)} rows to {path}")

    for season, group in labels.groupby("season"):
        flagged = group["drought_moderate_or_worse"]
        severe = group["drought_severe_or_worse"]
        print(
            f"  Season {season}: {flagged.mean():.1%} moderate or worse, {severe.mean():.1%} severe or worse "
            f"({flagged.notna().sum()} labelled of {len(group)})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
