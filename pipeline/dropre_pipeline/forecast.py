"""Issue a drought forecast for every district for one season.

Trains the tuned Random Forest (`random_forest.fit_random_forest`) on every
labelled year of the requested season, per target, and forecasts the season's
30 districts. The range is the 10th to 90th percentile of the per-tree
probabilities: model spread, not a confidence interval. The tier follows the
value the app shows: the forest probability when the season and target have
skill (`tiers.has_skill`), else the historical rate, which is always `Normal`.

Writes `data/forecasts/forecast_<year><season>_<issue_date>.csv` once, by
exclusive create: an issued forecast is never overwritten.

Run from `pipeline/`:  python -m dropre_pipeline.forecast --season B --year 2027
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from dropre_pipeline import random_forest
from dropre_pipeline.baselines import KEYS, TARGETS, historical_rate, model_table, read_labels
from dropre_pipeline.drought_labels import CLIMATE_OUT, LABELS_OUT
from dropre_pipeline.evaluation import RESULTS_OUT, labelled_years
from dropre_pipeline.features import (
    CANDIDATE_FEATURES,
    CCI_SM,
    CLIMATE,
    FEATURE_NAMES,
    ISSUE_MONTH,
    SEAS5_START_MONTH,
    build_features,
    issue_date,
    latest_known_month,
    month_end,
)
from dropre_pipeline.paths import CCI_SM_FILE, CLIMATE_INDICES_FILE, FORECASTS_DIR, REPO_ROOT, SEAS5_FILE
from dropre_pipeline.reported_events import DISTRICTS
from dropre_pipeline.tiers import TIERS, assign_tiers, has_skill, load_settings, reference_rates

MODEL = random_forest.MODEL
RANGE_PERCENTILES = (10, 90)
ROW_COLUMNS = [
    "district",
    "season",
    "year",
    "issue_date",
    "target",
    "probability",
    "prob_low",
    "prob_high",
    "historical_rate",
    "has_skill",
    "tier",
]
COLUMNS = ROW_COLUMNS + ["model_version", "data_as_of", "created_at"]
# Git paths whose uncommitted changes mark the model version `-dirty`.
VERSIONED_PATHS = ("pipeline", "data/processed")


# ---------- forecast ----------


def data_as_of(season: str, year: int) -> pd.Timestamp:
    """Last day of the latest climate month the season's features use."""
    return month_end(latest_known_month(issue_date(season, year), CLIMATE))


def tree_probabilities(search, X: np.ndarray) -> np.ndarray:
    """Probability of the positive class from every tree of the fitted forest: (n_trees, n_rows)."""
    rows = []
    for tree in search.best_estimator_.estimators_:
        proba = tree.predict_proba(X)
        classes = list(tree.classes_)
        # Trees see encoded labels; index 1 is the positive class. A tree that saw one class has one column.
        rows.append(proba[:, classes.index(1)] if 1 in classes else np.zeros(len(X)))
    return np.vstack(rows)


def forecast_rows(
    climate: pd.DataFrame,
    indices: pd.DataFrame,
    labels: pd.DataFrame,
    results: list[dict],
    settings: dict,
    season: str,
    year: int,
    satellite_soil: pd.DataFrame | None = None,
    seasonal: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """One forecast row per district and target (ROW_COLUMNS), sorted by target and district.

    `satellite_soil` is the CCI district table, needed when the season's forest
    uses `cci_sm_anomaly` (`random_forest.rf_features`); `seasonal` is the SEAS5
    district table, needed when it uses `seas5_rain_anomaly`.

    Raises ValueError when the season is unknown, the season's features are
    missing for a district, the satellite or seasonal table is missing or does
    not hold what the season needs, a label already exists for the season and
    year, a skill result is missing, or the training labels have a single class.
    """
    if season not in ISSUE_MONTH:
        raise ValueError(f"season must be one of {', '.join(ISSUE_MONTH)}, not {season!r}")
    issued = issue_date(season, year)

    label_columns = list(TARGETS.values())
    target_rows = labels[(labels["season"] == season) & (labels["year"] == year)]
    labelled = target_rows[target_rows[label_columns].notna().any(axis=1)]
    if not labelled.empty:
        raise ValueError(
            f"Season {season} {year} already has labels for {len(labelled)} districts: that is a hindcast, not a forecast"
        )
    skills = {target: has_skill(results, MODEL, season, target) for target in TARGETS}

    columns = random_forest.rf_features(season)
    if "cci_sm_anomaly" in columns:
        needed = latest_known_month(issued, CCI_SM)
        have = set() if satellite_soil is None else set(zip(satellite_soil["year"], satellite_soil["month"]))
        if (needed.year, needed.month) not in have:
            raise ValueError(
                f"Season {season} {year} needs satellite soil moisture for {needed:%B %Y}; "
                f"run python -m dropre_pipeline.district_cci_sm"
            )
    if "seas5_rain_anomaly" in columns:
        stored = set() if seasonal is None else set(
            seasonal.loc[
                (seasonal["season"] == season) & (seasonal["year"] == year) & seasonal["rain_mm"].notna(), "district"
            ]
        )
        if not DISTRICTS <= stored:
            start = pd.Timestamp(year, SEAS5_START_MONTH[season], 1)
            raise ValueError(
                f"Season {season} {year} needs the SEAS5 forecast started in {start:%B %Y}; "
                f"run python -m dropre_pipeline.district_seas5"
            )
    features = build_features(
        climate,
        indices,
        reference_years=set(climate["year"].unique().tolist()),
        satellite_soil=satellite_soil,
        seasonal=seasonal,
    )
    wide = features.pivot(index=KEYS, columns="feature_name", values="value")
    wide = wide.reindex(columns=FEATURE_NAMES + CANDIDATE_FEATURES).reset_index()
    wide.columns.name = None
    current = wide[(wide["season"] == season) & (wide["year"] == year)]
    missing = sorted(DISTRICTS - set(current["district"]))
    if missing:
        needed = latest_known_month(issued, CLIMATE)
        last = climate.sort_values(["year", "month"]).iloc[-1]
        raise ValueError(
            f"Season {season} {year} needs climate data for {needed:%B %Y}; the climate table ends at "
            f"{last['year']:.0f}-{last['month']:02.0f} ({len(missing)} districts without features, e.g. {missing[0]})"
        )
    current = current[current["district"].isin(DISTRICTS)].sort_values("district", ignore_index=True)

    years = set(labelled_years(labels))
    table = model_table(features, labels)
    train = table[(table["season"] == season) & table["year"].isin(years)]
    # Rates count every labelled year, including the first ones that have no features.
    season_labels = labels[(labels["season"] == season) & labels["year"].isin(years)]
    X = current[columns]

    frames = []
    for target, label in TARGETS.items():
        search = random_forest.fit_random_forest(train, label, columns)
        probability = search.predict_proba(X)[:, 1]
        low, high = np.percentile(tree_probabilities(search, X.to_numpy(dtype=float)), RANGE_PERCENTILES, axis=0)

        rate = historical_rate(season_labels, current, label)
        district_rates = season_labels[season_labels[label].notna()].groupby("district")[label].mean().astype(float)
        reference = reference_rates(rate, district_rates.mean())
        shown = probability if skills[target] else rate

        frame = current[KEYS].copy()
        frame["issue_date"] = f"{issued:%Y-%m-%d}"
        frame["target"] = target
        frame["probability"] = probability
        frame["prob_low"] = low
        frame["prob_high"] = high
        frame["historical_rate"] = rate
        frame["has_skill"] = skills[target]
        frame["tier"] = assign_tiers(shown, reference, settings)
        frames.append(frame)

    out = pd.concat(frames, ignore_index=True)[ROW_COLUMNS]
    for column in ("probability", "prob_low", "prob_high", "historical_rate"):
        out[column] = out[column].astype(float).round(4)
    return out.sort_values(["target", "district"], ignore_index=True)


# ---------- archive ----------


def forecast_path(table: pd.DataFrame, out_dir: Path) -> Path:
    keys = table[["year", "season", "issue_date"]].drop_duplicates()
    if len(keys) != 1:
        raise ValueError("a forecast file holds exactly one season, year and issue date")
    year, season, issued = keys.iloc[0]
    return Path(out_dir) / f"forecast_{int(year)}{season}_{issued}.csv"


def write_forecast(table: pd.DataFrame, out_dir: Path) -> Path:
    """Write the forecast by exclusive create. Raises FileExistsError, leaving the file untouched, if it exists."""
    path = forecast_path(table, out_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="") as handle:
        try:
            table[COLUMNS].to_csv(handle, index=False, lineterminator="\n", float_format="%.4f")
        except BaseException:
            handle.close()
            path.unlink(missing_ok=True)  # only a file this call created
            raise
    return path


def issue(
    climate: pd.DataFrame,
    indices: pd.DataFrame,
    labels: pd.DataFrame,
    results: list[dict],
    settings: dict,
    season: str,
    year: int,
    out_dir: Path,
    model_version: str,
    created_at: str,
    satellite_soil: pd.DataFrame | None = None,
    seasonal: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, Path]:
    """Forecast, stamp the version and dates, and archive. Returns the table and its path."""
    table = forecast_rows(climate, indices, labels, results, settings, season, year, satellite_soil, seasonal)
    table["model_version"] = model_version
    table["data_as_of"] = f"{data_as_of(season, year):%Y-%m-%d}"
    table["created_at"] = created_at
    return table, write_forecast(table, out_dir)


# ---------- command ----------


def git_model_version() -> str:
    """`random_forest@<short sha>`, with `-dirty` for uncommitted changes under VERSIONED_PATHS."""
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain", "--", *VERSIONED_PATHS],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return f"{MODEL}@unknown"
    return f"{MODEL}@{sha}{'-dirty' if status else ''}"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_inputs() -> tuple[
    pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict], dict, pd.DataFrame | None, pd.DataFrame | None
]:
    settings = load_settings()
    climate = pd.read_csv(CLIMATE_OUT)
    indices = pd.read_csv(CLIMATE_INDICES_FILE, parse_dates=["month"])
    labels = read_labels(LABELS_OUT)
    with open(RESULTS_OUT, encoding="utf-8") as handle:
        results = json.load(handle)["results"]
    satellite = pd.read_csv(CCI_SM_FILE) if CCI_SM_FILE.exists() else None
    seasonal = pd.read_csv(SEAS5_FILE) if SEAS5_FILE.exists() else None
    return climate, indices, labels, results, settings, satellite, seasonal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m dropre_pipeline.forecast", description=__doc__.splitlines()[0])
    parser.add_argument("--season", required=True, help="A or B")
    parser.add_argument("--year", required=True, type=int, help="year of the rains")
    parser.add_argument("--out-dir", type=Path, default=FORECASTS_DIR, help=f"default {FORECASTS_DIR}")
    args = parser.parse_args(argv)
    try:
        climate, indices, labels, results, settings, satellite, seasonal = load_inputs()
        table, path = issue(
            climate, indices, labels, results, settings, args.season, args.year, args.out_dir,
            git_model_version(), utc_now(), satellite, seasonal,
        )
    except (OSError, ValueError, KeyError) as error:
        print(f"forecast: failed: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {len(table)} rows to {path}")
    for target, rows in table.groupby("target"):
        counts = rows["tier"].value_counts()
        skill = "skill" if rows["has_skill"].iloc[0] else "no skill: tier from historical rate"
        print(f"  {target:<8} {', '.join(f'{tier} {counts.get(tier, 0)}' for tier in TIERS)}  ({skill})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
