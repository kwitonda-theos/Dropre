"""Calibrated Random Forest: sigmoid (Platt) calibration inside the training years.

For each season and target the forest is tuned once (`fit_random_forest`). Its
best hyperparameters are then wrapped in `CalibratedClassifierCV` with
`ensemble=False`: the calibration curve is fitted on out-of-fold predictions
over the same 5-year inner blocks of the training years, and the forest itself
is refit on all of them. The held-out years never reach tuning or calibration.
Sigmoid rather than isotonic, because there are only about 45 years per season.
"""

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier

from dropre_pipeline import random_forest as rf
from dropre_pipeline.baselines import KEYS, OUTPUT_COLUMNS, TARGETS

MODEL = "random_forest_calibrated"


def fit_calibrated(train: pd.DataFrame, label: str, best_params: dict) -> CalibratedClassifierCV:
    """Sigmoid-calibrated forest with `best_params`, fitted on `train` alone.

    `train` holds one season. Rows with an empty label are dropped. Raises
    ValueError if the remaining labels have only one class.
    """
    known = train[train[label].notna()].reset_index(drop=True)
    y = known[label].astype(int).to_numpy()
    season = ", ".join(sorted(known["season"].unique()))
    if np.unique(y).size < 2:
        raise ValueError(f"Season {season}: training labels for {label} have a single class")
    calibrated = CalibratedClassifierCV(
        RandomForestClassifier(n_estimators=rf.N_ESTIMATORS, random_state=rf.RANDOM_STATE, **best_params),
        method="sigmoid",
        cv=rf.inner_splits(known),
        ensemble=False,
        n_jobs=-1,
    )
    calibrated.fit(known[rf.rf_features(season)], y)
    return calibrated


def predict_random_forest_models(table: pd.DataFrame, train_years: set[int], test_years: set[int]) -> pd.DataFrame:
    """The tuned forest and its calibrated version, per season and target, from one grid search.

    Returns the long OUTPUT_COLUMNS table with `random_forest` and
    `random_forest_calibrated` rows; test rows with an empty label are left out.
    """
    frames = []
    for season, rows in table.groupby("season"):
        train = rows[rows["year"].isin(train_years)]
        test = rows[rows["year"].isin(test_years)]
        columns = rf.rf_features(season)
        for target, label in TARGETS.items():
            scored = test[test[label].notna()]
            if scored.empty:
                continue
            search = rf.fit_random_forest(train, label)
            calibrated = fit_calibrated(train, label, search.best_params_)
            probabilities = {
                rf.MODEL: search.predict_proba(scored[columns])[:, 1],
                MODEL: calibrated.predict_proba(scored[columns])[:, 1],
            }
            for model, probability in probabilities.items():
                frame = scored[KEYS].copy()
                frame["target"] = target
                frame["model"] = model
                frame["probability"] = probability
                frame["observed"] = scored[label].astype(int).to_numpy()
                frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return pd.concat(frames, ignore_index=True)[OUTPUT_COLUMNS]
