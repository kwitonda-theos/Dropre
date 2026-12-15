"""XGBoost drought forecasts, tuned only inside the training years.

The second model, compared with the Random Forest and the baselines. One
gradient-boosted classifier per season and target, pooled over districts. For
each outer fold the hyperparameters are chosen by a grid search whose own
validation folds are 5-year blocks of the training years (the Random Forest's
`inner_splits`), so the held-out years never influence the choice.

Named `xgboost_model` so it does not shadow the `xgboost` library.
"""

import numpy as np
import pandas as pd
from sklearn.model_selection import GridSearchCV
from xgboost import XGBClassifier

from dropre_pipeline.baselines import KEYS, OUTPUT_COLUMNS, TARGETS
from dropre_pipeline.features import FEATURE_NAMES
from dropre_pipeline.random_forest import inner_splits

MODEL = "xgboost"
# XGBoost handles missing values (NaN) natively.
XGB_FEATURES = list(FEATURE_NAMES)
N_ESTIMATORS = 200
RANDOM_STATE = 0
# Shallow, heavily regularized trees: only ~45 independent years per season.
# min_child_weight is a hessian sum p(1-p); at a 10-15 % base rate 10 is ~80 rows.
PARAM_GRID = {"max_depth": [1, 2, 3], "min_child_weight": [10, 50]}


def _classifier() -> XGBClassifier:
    return XGBClassifier(
        objective="binary:logistic",
        tree_method="hist",
        n_estimators=N_ESTIMATORS,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=RANDOM_STATE,
        # Single-threaded models, parallel candidates (as the Random Forest does).
        n_jobs=1,
    )


def fit_xgboost(train: pd.DataFrame, label: str) -> GridSearchCV:
    """Grid search over PARAM_GRID on `train` alone, refit on all of it with the best candidate.

    `train` holds one season. Rows with an empty label are dropped. Raises
    ValueError if the remaining labels have only one class.
    """
    known = train[train[label].notna()].reset_index(drop=True)
    y = known[label].astype(int).to_numpy()
    if np.unique(y).size < 2:
        season = ", ".join(sorted(known["season"].unique()))
        raise ValueError(f"Season {season}: training labels for {label} have a single class")
    search = GridSearchCV(
        _classifier(),
        PARAM_GRID,
        scoring="neg_brier_score",
        cv=inner_splits(known),
        refit=True,
        error_score="raise",
        n_jobs=-1,
    )
    search.fit(known[XGB_FEATURES], y)
    return search


def predict_xgboost(table: pd.DataFrame, train_years: set[int], test_years: set[int]) -> pd.DataFrame:
    """Fit a tuned XGBoost model on `train_years`, per season and target, and predict `test_years`.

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
            search = fit_xgboost(train, label)
            frame = scored[KEYS].copy()
            frame["target"] = target
            frame["model"] = MODEL
            frame["probability"] = search.predict_proba(scored[XGB_FEATURES])[:, 1].astype(float)
            frame["observed"] = scored[label].astype(int).to_numpy()
            frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return pd.concat(frames, ignore_index=True)[OUTPUT_COLUMNS]
