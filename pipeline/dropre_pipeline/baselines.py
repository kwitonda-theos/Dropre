"""Baseline drought forecasts: historical rate, persistence and logistic regression.

Every baseline fits on training years only and predicts held-out years, for two
targets (moderate-or-worse and severe-or-worse drought). The command scores them
leave-one-year-out: for each labelled year the features are rebuilt with the
other years as reference years, the baselines are fitted on those years, and the
held-out year is predicted. Writes the out-of-sample probabilities to
`data/features/baseline_predictions_loyo.csv`.

Run from `pipeline/`:  python -m dropre_pipeline.baselines
"""

import sys
import time

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from dropre_pipeline.drought_labels import CLIMATE_OUT, LABELS_OUT, _write_csv
from dropre_pipeline.features import FEATURE_NAMES, build_features
from dropre_pipeline.paths import CLIMATE_INDICES_FILE, FEATURES_DIR

PREDICTIONS_OUT = FEATURES_DIR / "baseline_predictions_loyo.csv"
KEYS = ["district", "season", "year"]
OUTPUT_COLUMNS = KEYS + ["target", "baseline", "probability", "observed"]

# Target name -> label column in drought_labels_season.csv.
TARGETS: dict[str, str] = {
    "moderate": "drought_moderate_or_worse",
    "severe": "drought_severe_or_worse",
}
PERSISTENCE_FEATURES = ["prev_season_spi"]
# One of each near-duplicate SPI/SPEI pair is kept (the SPI side).
LOGISTIC_FEATURES = [
    "oni_latest",
    "oni_change_3m",
    "dmi_latest",
    "dmi_change_3m",
    "spi_1",
    "spi_3",
    "soil_l2_anomaly",
    "prev_season_spi",
]
BASELINES = ("historical_rate", "persistence", "logistic")


# ---------- inputs ----------


def model_table(features: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """One row per district, season and year: a column per feature plus the label columns.

    `features` is the long table from `build_features`; only keys present in both
    tables are kept. Missing feature values stay NaN; empty labels stay NA.
    """
    wide = features.pivot(index=KEYS, columns="feature_name", values="value")
    wide = wide.reindex(columns=FEATURE_NAMES).reset_index()
    wide.columns.name = None
    return wide.merge(labels[KEYS + list(TARGETS.values())], on=KEYS, how="inner")


def read_labels(path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={column: "boolean" for column in TARGETS.values()})


# ---------- baselines ----------


def historical_rate(train: pd.DataFrame, test: pd.DataFrame, label: str) -> np.ndarray:
    """Share of training rows with `label` true, per district and season, for each test row."""
    known = train[train[label].notna()]
    rate = known.groupby(["district", "season"])[label].mean().astype(float).rename("rate")
    return test[["district", "season"]].join(rate, on=["district", "season"])["rate"].to_numpy()


def logistic(train: pd.DataFrame, test: pd.DataFrame, label: str, columns: list[str]) -> np.ndarray:
    """Probability of `label` from median imputation, scaling and L2 logistic regression.

    `train` and `test` hold one season. Raises ValueError if the training labels
    have only one class.
    """
    known = train[train[label].notna()]
    y = known[label].astype(int).to_numpy()
    if np.unique(y).size < 2:
        season = ", ".join(sorted(known["season"].unique()))
        raise ValueError(f"Season {season}: training labels for {label} have a single class")
    model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression())
    model.fit(known[columns], y)
    return model.predict_proba(test[columns])[:, 1]


def predict_baselines(table: pd.DataFrame, train_years: set[int], test_years: set[int]) -> pd.DataFrame:
    """Fit every baseline and target on `train_years`, per season, and predict `test_years`.

    Returns the long OUTPUT_COLUMNS table; test rows with an empty label are left out.
    """
    frames = []
    for season, rows in table.groupby("season"):
        train = rows[rows["year"].isin(train_years)]
        test = rows[rows["year"].isin(test_years)]
        for target, label in TARGETS.items():
            scored = test[test[label].notna()]
            if scored.empty:
                continue
            predictions = {
                "historical_rate": historical_rate(train, scored, label),
                "persistence": logistic(train, scored, label, PERSISTENCE_FEATURES),
                "logistic": logistic(train, scored, label, LOGISTIC_FEATURES),
            }
            for baseline in BASELINES:
                frame = scored[KEYS].copy()
                frame["target"] = target
                frame["baseline"] = baseline
                frame["probability"] = predictions[baseline]
                frame["observed"] = scored[label].astype(int).to_numpy()
                frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return pd.concat(frames, ignore_index=True)[OUTPUT_COLUMNS]


def leave_one_year_out(
    climate: pd.DataFrame, indices: pd.DataFrame, labels: pd.DataFrame
) -> pd.DataFrame:
    """Out-of-sample baseline probabilities for every labelled year.

    For each year, features are rebuilt with the other labelled years as reference
    years, and the baselines are fitted on those years only.
    """
    labelled = labels[labels[list(TARGETS.values())].notna().any(axis=1)]
    years = sorted(int(y) for y in labelled["year"].unique())
    frames = []
    for year in years:
        train_years = set(years) - {year}
        features = build_features(climate, indices, reference_years=train_years)
        table = model_table(features, labels)
        frames.append(predict_baselines(table, train_years, {year}))
    out = pd.concat(frames, ignore_index=True)
    return out.sort_values(["season", "target", "baseline", "district", "year"], ignore_index=True)


def brier_summary(predictions: pd.DataFrame) -> pd.DataFrame:
    """Mean Brier score per season, target and baseline."""
    error = (predictions["probability"] - predictions["observed"]) ** 2
    return (
        predictions.assign(brier=error)
        .groupby(["season", "target", "baseline"])["brier"]
        .agg(["mean", "count"])
        .reset_index()
    )


# ---------- command ----------


def main() -> int:
    start = time.monotonic()
    try:
        climate = pd.read_csv(CLIMATE_OUT)
        indices = pd.read_csv(CLIMATE_INDICES_FILE, parse_dates=["month"])
        labels = read_labels(LABELS_OUT)
        predictions = leave_one_year_out(climate, indices, labels)
        _write_csv(predictions, PREDICTIONS_OUT)
    except (OSError, ValueError, KeyError) as error:
        print(f"baselines: failed: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {len(predictions)} rows to {PREDICTIONS_OUT}")
    print("Leave-one-year-out mean Brier score (lower is better):")
    for row in brier_summary(predictions).itertuples(index=False):
        print(f"  Season {row.season}  {row.target:<8}  {row.baseline:<15}  {row.mean:.4f}  (n={row.count})")
    print(f"Took {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
