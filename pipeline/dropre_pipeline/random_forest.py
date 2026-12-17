"""Random Forest drought forecasts, tuned only inside the training years.

One forest per season and target, pooled over districts. For each outer fold
the hyperparameters are chosen by a grid search whose own validation folds are
5-year blocks of the training years, so the held-out years never influence the
choice. `evaluation.py` runs it through the year-blocked cross-validation.
"""

from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV

from dropre_pipeline.baselines import KEYS, OUTPUT_COLUMNS, TARGETS, year_blocks
from dropre_pipeline.features import FEATURE_NAMES

MODEL = "random_forest"
# Trees cope with the SPI/SPEI near-duplicates and with missing values (NaN).
RF_FEATURES = list(FEATURE_NAMES)
# Candidate inputs kept per season because they improved both targets' Brier
# scores in `extra_inputs.py` (see data/evaluation/extra_inputs.json):
# satellite soil moisture (feature 22a) and the SEAS5 seasonal rainfall forecast
# (feature 22c) helped Season B only.
KEPT_EXTRA_FEATURES: dict[str, list[str]] = {"A": [], "B": ["cci_sm_anomaly", "seas5_rain_anomaly"]}
N_ESTIMATORS = 300
RANDOM_STATE = 0
# Heavily smoothed trees: the year-level inputs (ONI, DMI) give only ~45
# independent years per season, and a first grid (leaf 5-50) chose its largest leaf.
PARAM_GRID = {"min_samples_leaf": [50, 100, 200], "max_depth": [3, 5, None], "max_features": ["sqrt"]}


def rf_features(season: str) -> list[str]:
    """The forest's input columns for `season`: RF_FEATURES plus the season's kept extras."""
    return RF_FEATURES + KEPT_EXTRA_FEATURES.get(season, [])


def inner_splits(train: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    """(fit, validation) positional index pairs over `train`, one per block of its years."""
    years = train["year"].to_numpy()
    splits = []
    for block in year_blocks(np.unique(years)):
        inside = np.isin(years, block)
        splits.append((np.flatnonzero(~inside), np.flatnonzero(inside)))
    return splits


def fit_random_forest(train: pd.DataFrame, label: str, features: list[str] | None = None) -> GridSearchCV:
    """Grid search over PARAM_GRID on `train` alone, refit on all of it with the best candidate.

    `train` holds one season; `features` are the input columns (default: that
    season's `rf_features`). Rows with an empty label are dropped. Raises
    ValueError if the remaining labels have only one class.
    """
    known = train[train[label].notna()].reset_index(drop=True)
    y = known[label].astype(int).to_numpy()
    season = ", ".join(sorted(known["season"].unique()))
    if np.unique(y).size < 2:
        raise ValueError(f"Season {season}: training labels for {label} have a single class")
    if features is None:
        features = rf_features(season)
    search = GridSearchCV(
        RandomForestClassifier(n_estimators=N_ESTIMATORS, random_state=RANDOM_STATE),
        PARAM_GRID,
        scoring="neg_brier_score",
        cv=inner_splits(known),
        refit=True,
        error_score="raise",
        # Parallel candidates, single-threaded forests: twice as fast as parallel
        # trees here, and bit-identical between runs.
        n_jobs=-1,
    )
    search.fit(known[features], y)
    return search


def predict_random_forest(
    table: pd.DataFrame,
    train_years: set[int],
    test_years: set[int],
    features: Callable[[str], list[str]] = rf_features,
    model: str = MODEL,
) -> pd.DataFrame:
    """Fit a tuned forest on `train_years`, per season and target, and predict `test_years`.

    `features(season)` gives the input columns and `model` is the name in the output.
    Returns the long OUTPUT_COLUMNS table; test rows with an empty label are left out.
    """
    frames = []
    for season, rows in table.groupby("season"):
        train = rows[rows["year"].isin(train_years)]
        test = rows[rows["year"].isin(test_years)]
        columns = features(season)
        for target, label in TARGETS.items():
            scored = test[test[label].notna()]
            if scored.empty:
                continue
            search = fit_random_forest(train, label, columns)
            frame = scored[KEYS].copy()
            frame["target"] = target
            frame["model"] = model
            frame["probability"] = search.predict_proba(scored[columns])[:, 1]
            frame["observed"] = scored[label].astype(int).to_numpy()
            frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return pd.concat(frames, ignore_index=True)[OUTPUT_COLUMNS]
