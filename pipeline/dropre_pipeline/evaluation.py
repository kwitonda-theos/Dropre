"""Year-blocked cross-validation and scores shared by every drought model.

The labelled years are cut into consecutive 5-year blocks. Each fold holds out
one block (all districts together), rebuilds the features with the other years
as reference years, and asks a predictor for probabilities on the held-out
block. Scores are the Brier score, the Brier skill score against the
historical-rate baseline, reliability bins and precision-recall. The command
scores the baselines, the Random Forest and XGBoost on the same rows.

Writes `data/evaluation/evaluation_results.json` (tracked) and
`data/features/predictions_blocked.csv` (gitignored).

Run from `pipeline/`:  python -m dropre_pipeline.evaluation
"""

import json
import os
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve

from dropre_pipeline.baselines import (
    BLOCK_YEARS,
    KEYS,
    TARGETS,
    model_table,
    predict_baselines,
    read_labels,
    year_blocks,
)
from dropre_pipeline.drought_labels import CLIMATE_OUT, LABELS_OUT, _write_csv
from dropre_pipeline.features import build_features
from dropre_pipeline.paths import CLIMATE_INDICES_FILE, EVALUATION_DIR, FEATURES_DIR
from dropre_pipeline.random_forest import predict_random_forest
from dropre_pipeline.xgboost_model import predict_xgboost

RESULTS_OUT = EVALUATION_DIR / "evaluation_results.json"
PREDICTIONS_OUT = FEATURES_DIR / "predictions_blocked.csv"
STALE_PREDICTIONS = FEATURES_DIR / "baseline_predictions_loyo.csv"  # written by feature 10

REFERENCE_MODEL = "historical_rate"
RELIABILITY_BINS = 10
RECALL_GRID = np.round(np.arange(21) * 0.05, 2)
SCOPES = ("overall", "district", "decade")

# predict(table, train_years, test_years) -> long table with PREDICTION_COLUMNS.
Predictor = Callable[[pd.DataFrame, set[int], set[int]], pd.DataFrame]
PREDICTION_COLUMNS = KEYS + ["target", "model", "probability", "observed"]


# ---------- splits ----------


def labelled_years(labels: pd.DataFrame) -> list[int]:
    """Years with at least one non-empty label."""
    labelled = labels[labels[list(TARGETS.values())].notna().any(axis=1)]
    return sorted(int(y) for y in labelled["year"].unique())


def cross_validate(
    climate: pd.DataFrame,
    indices: pd.DataFrame,
    labels: pd.DataFrame,
    predict: Predictor,
    folds: list[list[int]],
) -> pd.DataFrame:
    """Out-of-sample predictions: each fold's years predicted by a fit on the other labelled years.

    Features are rebuilt for each fold with the training years as reference years.
    """
    years = set(labelled_years(labels))
    frames = []
    for fold in folds:
        test_years = set(fold)
        train_years = years - test_years
        features = build_features(climate, indices, reference_years=train_years)
        table = model_table(features, labels)
        frames.append(predict(table, train_years, test_years))
    out = pd.concat(frames, ignore_index=True)[PREDICTION_COLUMNS]
    if out.duplicated(KEYS + ["target", "model"]).any():
        raise ValueError("folds overlap: a row was predicted more than once")
    return out.sort_values(["season", "target", "model", "district", "year"], ignore_index=True)


# ---------- scores ----------


def _round(value: float | None) -> float | None:
    if value is None or not np.isfinite(value):
        return None
    return round(float(value), 4)


def reliability_bins(probability: np.ndarray, observed: np.ndarray) -> list[dict]:
    """Equal-width bins [0, 0.1), ..., [0.9, 1.0]; empty bins are left out."""
    index = np.floor(np.round(probability * RELIABILITY_BINS, 9)).astype(int)
    index = np.clip(index, 0, RELIABILITY_BINS - 1)
    bins = []
    for i in range(RELIABILITY_BINS):
        inside = index == i
        if not inside.any():
            continue
        bins.append(
            {
                "bin_low": round(i / RELIABILITY_BINS, 1),
                "bin_high": round((i + 1) / RELIABILITY_BINS, 1),
                "count": int(inside.sum()),
                "mean_forecast": _round(probability[inside].mean()),
                "observed_frequency": _round(observed[inside].mean()),
            }
        )
    return bins


def precision_recall(probability: np.ndarray, observed: np.ndarray) -> tuple[float | None, list[dict] | None]:
    """Average precision and interpolated precision at recall 0.00, 0.05, ..., 1.00.

    Precision at r is the highest precision reached with recall >= r. Both are
    None when there are no events.
    """
    if observed.sum() == 0:
        return None, None
    precision, recall, _ = precision_recall_curve(observed, probability)
    curve = [
        {"recall": float(r), "precision": _round(precision[recall >= r].max())} for r in RECALL_GRID
    ]
    return _round(average_precision_score(observed, probability)), curve


def score(predictions: pd.DataFrame) -> list[dict]:
    """EvaluationResult records per model, season and target, overall, per district and per decade.

    The Brier skill score compares each model with the historical-rate
    predictions for the same district, season, year and target.
    """
    key = KEYS + ["target"]
    reference = predictions.loc[predictions["model"] == REFERENCE_MODEL, key + ["probability"]]
    joined = predictions.merge(
        reference.rename(columns={"probability": "reference"}), on=key, how="left", validate="many_to_one"
    )
    if joined["reference"].isna().any():
        raise ValueError(f"some predictions have no {REFERENCE_MODEL} prediction to compare with")
    joined["decade"] = joined["year"] // 10 * 10

    results = []
    group_keys = {"overall": [], "district": ["district"], "decade": ["decade"]}
    for scope in SCOPES:
        for group, rows in joined.groupby(["model", "season", "target"] + group_keys[scope]):
            model, season, target = group[:3]
            probability = rows["probability"].to_numpy(dtype=float)
            observed = rows["observed"].to_numpy(dtype=float)
            brier = float(np.mean((probability - observed) ** 2))
            reference_brier = float(np.mean((rows["reference"].to_numpy(dtype=float) - observed) ** 2))
            skill = 1 - brier / reference_brier if reference_brier > 0 else None
            overall = scope == "overall"
            average_precision, curve = precision_recall(probability, observed) if overall else (None, None)
            results.append(
                {
                    "model_version": model,
                    "season": season,
                    "target": target,
                    "scope": scope,
                    "district": group[3] if scope == "district" else None,
                    "decade": int(group[3]) if scope == "decade" else None,
                    "test_years": sorted(int(y) for y in rows["year"].unique()),
                    "n": len(rows),
                    "n_events": int(observed.sum()),
                    "brier": _round(brier),
                    "brier_skill_score": _round(skill),
                    "baseline": REFERENCE_MODEL,
                    "reliability_bins": reliability_bins(probability, observed) if overall else None,
                    "average_precision": average_precision,
                    "base_rate": _round(observed.mean()),
                    "pr_curve": curve,
                    "hits": None,
                    "misses": None,
                    "false_alarms": None,
                    "correct_negatives": None,
                }
            )
    results.sort(
        key=lambda r: (r["model_version"], r["season"], r["target"], r["scope"], r["district"] or "", r["decade"] or 0)
    )
    return results


# ---------- command ----------


def predict_all_models(table: pd.DataFrame, train_years: set[int], test_years: set[int]) -> pd.DataFrame:
    """The baselines, the Random Forest and XGBoost, fitted on `train_years` and predicting `test_years`."""
    return pd.concat(
        [
            predict_baselines(table, train_years, test_years),
            predict_random_forest(table, train_years, test_years),
            predict_xgboost(table, train_years, test_years),
        ],
        ignore_index=True,
    )


def _write_json(data: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def main() -> int:
    start = time.monotonic()
    try:
        climate = pd.read_csv(CLIMATE_OUT)
        indices = pd.read_csv(CLIMATE_INDICES_FILE, parse_dates=["month"])
        labels = read_labels(LABELS_OUT)
        folds = year_blocks(labelled_years(labels))
        predictions = cross_validate(climate, indices, labels, predict_all_models, folds)
        results = score(predictions)
        _write_csv(predictions, PREDICTIONS_OUT)
        _write_json(
            {
                "split": {"scheme": "year_blocks", "block_years": BLOCK_YEARS, "folds": folds},
                "reference_model": REFERENCE_MODEL,
                "results": results,
            },
            RESULTS_OUT,
        )
        STALE_PREDICTIONS.unlink(missing_ok=True)
    except (OSError, ValueError, KeyError) as error:
        print(f"evaluation: failed: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {len(predictions)} predictions to {PREDICTIONS_OUT}")
    print(f"Wrote {len(results)} results to {RESULTS_OUT}")
    print(f"Folds: {', '.join(f'{f[0]}-{f[-1]}' for f in folds)}")
    print("Overall, out of sample (Brier lower is better; BSS vs historical rate, higher is better):")
    for r in results:
        if r["scope"] != "overall":
            continue
        skill = "  n/a " if r["brier_skill_score"] is None else f"{r['brier_skill_score']:+.3f}"
        print(
            f"  Season {r['season']}  {r['target']:<8}  {r['model_version']:<15}  "
            f"Brier {r['brier']:.4f}  BSS {skill}  AP {r['average_precision']:.3f}  (n={r['n']})"
        )
    print(f"Took {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
