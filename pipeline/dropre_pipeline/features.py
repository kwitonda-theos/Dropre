"""Leak-free model inputs for every district, season and year.

Each feature uses only data published by the season's issue date (Season A: 31
August, Season B: last day of February). Climatology-based values (SPI/SPEI fits
and the soil-moisture anomalies) are fitted only on the reference years given, so
evaluation can keep test years out of the inputs.

Writes a long table (`district, season, year, issue_date, feature_name, value,
known_at`) to `data/features/features_season.csv`, fitted on all years.

Run from `pipeline/`:  python -m dropre_pipeline.features
"""

import sys

import numpy as np
import pandas as pd

from dropre_pipeline.drought_labels import (
    CLIMATE_OUT,
    MIN_VALUES,
    _write_csv,
    season_labels,
    standardized_table,
)
from dropre_pipeline.paths import CCI_SM_FILE, CLIMATE_INDICES_FILE, FEATURES_DIR, SEAS5_FILE

FEATURES_OUT = FEATURES_DIR / "features_season.csv"
COLUMNS = ["district", "season", "year", "issue_date", "feature_name", "value", "known_at"]

# Season -> calendar month of the issue date (its last day).
ISSUE_MONTH: dict[str, int] = {"A": 8, "B": 2}
# Season -> (season, year offset) of the latest season that has ended by the issue date.
PREVIOUS_SEASON: dict[str, tuple[str, int]] = {"A": ("B", 0), "B": ("A", -1)}
# Season -> last month of its rain window (as in drought_labels.SEASONS).
SEASON_END_MONTH: dict[str, int] = {"A": 12, "B": 5}
# Season -> start month of the SEAS5 forecast used for it (as in district_seas5.START_MONTH).
SEAS5_START_MONTH: dict[str, int] = {"A": 8, "B": 2}

CLIMATE = "climate"
ONI = "nino34_oni"
DMI = "iod_dmi"
CCI_SM = "cci_sm"
SEAS5 = "seas5"
# Days after a month ends before its value is published. Evidence:
# - climate: CHIRPS v3 final monthly data appears in the following month; 30 days
#   is a conservative allowance (ERA5-Land is faster, ~5 days).
# - ONI: November 2026 was already in the CPC file fetched on 2026-12-10.
# - DMI: the NOAA PSL file fetched on 2026-12-10 ended at May 2026 (May 31 + 193 days).
# - cci_sm: November 2026 was in the CDS satellite-soil-moisture ICDR on 2026-12-17
#   (Nov 30 + 17 days); see district_cci_sm.py.
# - seas5: counted from day 1 of the start month, not a month end. The CDS page
#   gives ECMWF's release as the 6th at 12 UTC, older C3S documentation the 13th
#   at 12 UTC; the later one is used, so a start is known on the 14th. See
#   district_seas5.py.
LAG_DAYS: dict[str, int] = {CLIMATE: 30, ONI: 15, DMI: 193, CCI_SM: 17, SEAS5: 13}

FEATURE_NAMES = [
    "oni_latest",
    "oni_change_3m",
    "dmi_latest",
    "dmi_change_3m",
    "spi_1",
    "spi_3",
    "spei_3",
    "soil_l2_anomaly",
    "prev_season_spi",
    "prev_season_spei",
]
# Inputs under test (feature 22): built when their table is given, but used by a
# model only once `extra_inputs.py` shows they improve its skill.
CANDIDATE_FEATURES = ["cci_sm_anomaly", "seas5_rain_anomaly"]


# ---------- dates ----------


def month_end(month_start: pd.Timestamp) -> pd.Timestamp:
    return month_start + pd.offsets.MonthEnd(0)


def issue_date(season: str, year: int) -> pd.Timestamp:
    """Last day of August (Season A) or February (Season B) of `year`."""
    return month_end(pd.Timestamp(year, ISSUE_MONTH[season], 1))


def known_at(month_start: pd.Timestamp, source: str) -> pd.Timestamp:
    """When a month's value from `source` is published."""
    return month_end(month_start) + pd.Timedelta(days=LAG_DAYS[source])


def forecast_known_at(start: pd.Timestamp) -> pd.Timestamp:
    """When a SEAS5 forecast started in the month of `start` is published."""
    return pd.Timestamp(start.year, start.month, 1) + pd.Timedelta(days=LAG_DAYS[SEAS5])


def latest_known_month(issue: pd.Timestamp, source: str) -> pd.Timestamp:
    """First day of the latest month whose `source` value is known by `issue`."""
    cutoff = issue - pd.Timedelta(days=LAG_DAYS[source])
    month = pd.Timestamp(cutoff.year, cutoff.month, 1)
    if month_end(month) > cutoff:
        month -= pd.DateOffset(months=1)
    return month


# ---------- inputs ----------


def soil_anomaly(climate: pd.DataFrame, reference_years: set[int], column: str = "soil_m3_l2") -> pd.Series:
    """`column` as a z-score per district and calendar month, against the reference years."""
    in_reference = climate["year"].isin(reference_years)
    reference = climate.loc[in_reference].groupby(["district", "month"])[column]
    stats = pd.DataFrame({"mean": reference.mean(), "std": reference.std(), "n": reference.count()})
    stats.loc[(stats["n"] < MIN_VALUES) | ~(stats["std"] > 0), ["mean", "std"]] = np.nan
    joined = climate[["district", "month"]].join(stats, on=["district", "month"])
    return (climate[column] - joined["mean"]) / joined["std"]


def seasonal_anomaly(seasonal: pd.DataFrame, reference_years: set[int]) -> pd.Series:
    """SEAS5 season totals as z-scores per district and season against the reference years.

    Indexed by (district, season, year); same minimum count and zero-spread rules as `soil_anomaly`.
    """
    renamed = seasonal.rename(columns={"season": "month", "rain_mm": "value"})
    anomaly = soil_anomaly(renamed, reference_years, column="value")
    return pd.Series(anomaly.to_numpy(), index=pd.MultiIndex.from_frame(seasonal[["district", "season", "year"]]))


def _index_series(indices: pd.DataFrame, name: str) -> pd.Series:
    rows = indices[indices["index_name"] == name]
    return pd.Series(rows["value"].to_numpy(), index=pd.to_datetime(rows["month"]))


def _index_features(series: pd.Series, issue: pd.Timestamp, source: str, prefix: str) -> list[tuple]:
    month = latest_known_month(issue, source)
    latest = series.get(month, np.nan)
    earlier = series.get(month - pd.DateOffset(months=3), np.nan)
    when = known_at(month, source)
    return [(f"{prefix}_latest", latest, when), (f"{prefix}_change_3m", latest - earlier, when)]


def check_known(features: pd.DataFrame) -> None:
    """Raise if any feature was published after its issue date."""
    late = features["known_at"] > features["issue_date"]
    if late.any():
        row = features[late].iloc[0]
        raise ValueError(
            f"{row['feature_name']} for {row['district']} {row['season']} {row['year']} is known on "
            f"{row['known_at']:%Y-%m-%d}, after the issue date {row['issue_date']:%Y-%m-%d}"
        )


def build_features(
    climate: pd.DataFrame,
    indices: pd.DataFrame,
    reference_years: set[int],
    satellite_soil: pd.DataFrame | None = None,
    seasonal: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Long feature table: one row per district, season, year and feature.

    `climate` is the merged monthly table (`climate_district_monthly.csv`, with
    `pet_mm`); `indices` is the long ONI/DMI table with `month` as dates. A
    (district, season, year) gets rows only when the climate table holds its
    latest known month; missing inputs give NaN values. `satellite_soil` is the
    CCI district table (`district, year, month, sm_m3`); when given, every row
    also gets `cci_sm_anomaly` from the latest CCI month known by the issue date.
    `seasonal` is the SEAS5 district table (`district, season, year, start_month,
    rain_mm`); when given, every row also gets `seas5_rain_anomaly` from the
    forecast started in that season's start month, known on its release date
    (NaN when it is missing or released after the issue date).
    """
    climate = climate.sort_values(["district", "year", "month"], ignore_index=True)
    standardized, _ = standardized_table(climate, reference_years)
    standardized["soil_l2_anomaly"] = soil_anomaly(climate, reference_years)
    by_month = standardized.set_index(["district", "year", "month"])
    previous = season_labels(standardized).set_index(["district", "season", "year"])
    oni, dmi = _index_series(indices, ONI), _index_series(indices, DMI)
    satellite = None
    if satellite_soil is not None:
        anomaly = soil_anomaly(satellite_soil, reference_years, column="sm_m3")
        satellite = pd.Series(
            anomaly.to_numpy(), index=pd.MultiIndex.from_frame(satellite_soil[["district", "year", "month"]])
        )

    forecast = seasonal_anomaly(seasonal, reference_years) if seasonal is not None else None

    rows: list[tuple] = []
    years = range(int(climate["year"].min()), int(climate["year"].max()) + 2)
    for season in ISSUE_MONTH:
        prev_season, prev_offset = PREVIOUS_SEASON[season]
        for year in years:
            issue = issue_date(season, year)
            month = latest_known_month(issue, CLIMATE)
            climate_known = known_at(month, CLIMATE)
            prev_year = year + prev_offset
            prev_known = known_at(pd.Timestamp(prev_year, SEASON_END_MONTH[prev_season], 1), CLIMATE)
            shared = _index_features(oni, issue, ONI, "oni") + _index_features(dmi, issue, DMI, "dmi")
            sat_month = latest_known_month(issue, CCI_SM)
            sat_known = known_at(sat_month, CCI_SM)
            released = forecast_known_at(pd.Timestamp(year, SEAS5_START_MONTH[season], 1))
            for district in climate["district"].unique():
                key = (district, month.year, month.month)
                if key not in by_month.index:
                    continue
                current = by_month.loc[key]
                prev_key = (district, prev_season, prev_year)
                prev = previous.loc[prev_key] if prev_key in previous.index else None
                values = shared + [
                    (name, current[name], climate_known)
                    for name in ("spi_1", "spi_3", "spei_3", "soil_l2_anomaly")
                ] + [
                    ("prev_season_spi", np.nan if prev is None else prev["spi"], prev_known),
                    ("prev_season_spei", np.nan if prev is None else prev["spei"], prev_known),
                ]
                if satellite is not None:
                    value = satellite.get((district, sat_month.year, sat_month.month), np.nan)
                    values.append(("cci_sm_anomaly", value, sat_known))
                if forecast is not None:
                    if released <= issue:
                        values.append(("seas5_rain_anomaly", forecast.get((district, season, year), np.nan), released))
                    else:
                        values.append(("seas5_rain_anomaly", np.nan, issue))
                rows.extend((district, season, year, issue, name, value, when) for name, value, when in values)

    features = pd.DataFrame(rows, columns=COLUMNS)
    features["value"] = features["value"].astype(float)
    check_known(features)
    return features.sort_values(["district", "season", "year", "feature_name"], ignore_index=True)


# ---------- command ----------


def main() -> int:
    try:
        climate = pd.read_csv(CLIMATE_OUT)
        indices = pd.read_csv(CLIMATE_INDICES_FILE, parse_dates=["month"])
        satellite = pd.read_csv(CCI_SM_FILE) if CCI_SM_FILE.exists() else None
        seasonal = pd.read_csv(SEAS5_FILE) if SEAS5_FILE.exists() else None
        features = build_features(climate, indices, set(climate["year"].unique().tolist()), satellite, seasonal)
        out = features.copy()
        for column in ("issue_date", "known_at"):
            out[column] = out[column].dt.strftime("%Y-%m-%d")
        _write_csv(out, FEATURES_OUT)
    except (OSError, ValueError, KeyError) as error:
        print(f"features: failed: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {len(features)} rows to {FEATURES_OUT}")
    keys = features.drop_duplicates(["district", "season", "year"])
    for season, group in keys.groupby("season"):
        print(f"  Season {season}: {len(group)} district-years, {group['year'].min()} to {group['year'].max()}")
    filled = features.groupby("feature_name")["value"].agg(lambda v: v.notna().sum())
    found = {"cci_sm_anomaly": satellite is not None, "seas5_rain_anomaly": seasonal is not None}
    for name in FEATURE_NAMES + [name for name in CANDIDATE_FEATURES if found[name]]:
        print(f"  {name}: {filled.get(name, 0)} of {len(keys)} filled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
