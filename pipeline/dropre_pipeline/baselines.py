"""Baseline drought forecasts: historical rate, persistence and logistic regression.

Every baseline fits on training years only and predicts held-out years, for two
targets (moderate-or-worse and severe-or-worse drought). `evaluation.py` runs
them through the year-blocked cross-validation. This module also holds the
inputs every model shares: the model table, the targets and the year blocks.
"""

from collections.abc import Iterable

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from dropre_pipeline.features import CANDIDATE_FEATURES, FEATURE_NAMES

KEYS = ["district", "season", "year"]
OUTPUT_COLUMNS = KEYS + ["target", "model", "probability", "observed"]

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
# Years held out together in cross-validation, and in tuning inside training years.
BLOCK_YEARS = 5


# ---------- inputs ----------


def model_table(features: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """One row per district, season and year: a column per feature plus the label columns.

    `features` is the long table from `build_features`; only keys present in both
    tables are kept. Missing feature values stay NaN; empty labels stay NA.
    Candidate inputs get a column too (NaN when not built); the baselines use
    only FEATURE_NAMES.
    """
    wide = features.pivot(index=KEYS, columns="feature_name", values="value")
    wide = wide.reindex(columns=FEATURE_NAMES + CANDIDATE_FEATURES).reset_index()
    wide.columns.name = None
    return wide.merge(labels[KEYS + list(TARGETS.values())], on=KEYS, how="inner")


def read_labels(path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={column: "boolean" for column in TARGETS.values()})


def year_blocks(years: Iterable[int], size: int = BLOCK_YEARS) -> list[list[int]]:
    """Consecutive blocks of `size` calendar years, counted from the first year."""
    years = sorted(set(int(y) for y in years))
    blocks: dict[int, list[int]] = {}
    for year in years:
        blocks.setdefault((year - years[0]) // size, []).append(year)
    return [blocks[key] for key in sorted(blocks)]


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
                frame["model"] = baseline
                frame["probability"] = predictions[baseline]
                frame["observed"] = scored[label].astype(int).to_numpy()
                frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return pd.concat(frames, ignore_index=True)[OUTPUT_COLUMNS]
