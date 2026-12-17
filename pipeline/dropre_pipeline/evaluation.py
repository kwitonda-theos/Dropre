"""Year-blocked cross-validation and scores shared by every drought model.

The labelled years are cut into consecutive 5-year blocks. Each fold holds out
one block (all districts together), rebuilds the features with the other years
as reference years, and asks a predictor for probabilities on the held-out
block. Scores are the Brier score, the Brier skill score against the
historical-rate baseline, reliability bins, precision-recall, and hits, misses,
false alarms and correct negatives from the risk tiers in `pipeline/tiers.json`.
The command scores the baselines, the Random Forest (raw and calibrated) and
XGBoost on the same rows.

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
from dropre_pipeline.paths import CCI_SM_FILE, CLIMATE_INDICES_FILE, EVALUATION_DIR, FEATURES_DIR, SEAS5_FILE
from dropre_pipeline.calibration import predict_random_forest_models
from dropre_pipeline.tiers import assign_tiers, is_drought_call, load_settings, reference_rates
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
    satellite_soil: pd.DataFrame | None = None,
    seasonal: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Out-of-sample predictions: each fold's years predicted by a fit on the other labelled years.

    Features are rebuilt for each fold with the training years as reference years;
    `satellite_soil` and `seasonal` are passed on to `build_features`.
    """
    years = set(labelled_years(labels))
    frames = []
    for fold in folds:
        test_years = set(fold)
        train_years = years - test_years
        features = build_features(
            climate, indices, reference_years=train_years, satellite_soil=satellite_soil, seasonal=seasonal
        )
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


def score(predictions: pd.DataFrame, settings: dict | None = None) -> list[dict]:
    """EvaluationResult records per model, season and target, overall, per district and per decade.

    The Brier skill score compares each model with the historical-rate
    predictions for the same district, season, year and target. Every
    probability also gets a risk tier against that historical rate (or, where it
    is 0, the mean of all districts' rates for the same season, target and year,
    which share the fold's training years); tiers at or above the settings'
    `drought_call_tier` are drought calls, counted as hits or false alarms.
    `settings` defaults to `tiers.load_settings()`.
    """
    if settings is None:
        settings = load_settings()
    key = KEYS + ["target"]
    reference = predictions.loc[predictions["model"] == REFERENCE_MODEL, key + ["probability"]]
    joined = predictions.merge(
        reference.rename(columns={"probability": "reference"}), on=key, how="left", validate="many_to_one"
    )
    if joined["reference"].isna().any():
        raise ValueError(f"some predictions have no {REFERENCE_MODEL} prediction to compare with")
    season_rate = reference.groupby(["season", "target", "year"])["probability"].mean().rename("season_rate")
    joined = joined.join(season_rate, on=["season", "target", "year"])
    tier_reference = reference_rates(joined["reference"].to_numpy(dtype=float), joined["season_rate"].to_numpy(dtype=float))
    joined["call"] = is_drought_call(assign_tiers(joined["probability"].to_numpy(dtype=float), tier_reference, settings), settings)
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
            call = rows["call"].to_numpy(dtype=bool)
            event = observed == 1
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
                    "hits": int((call & event).sum()),
                    "misses": int((~call & event).sum()),
                    "false_alarms": int((call & ~event).sum()),
                    "correct_negatives": int((~call & ~event).sum()),
                }
            )
    results.sort(
        key=lambda r: (r["model_version"], r["season"], r["target"], r["scope"], r["district"] or "", r["decade"] or 0)
    )
    return results


# ---------- command ----------


def predict_all_models(table: pd.DataFrame, train_years: set[int], test_years: set[int]) -> pd.DataFrame:
    """The baselines, the Random Forest (raw and calibrated) and XGBoost, fitted on `train_years`, predicting `test_years`."""
    return pd.concat(
        [
            predict_baselines(table, train_years, test_years),
            predict_random_forest_models(table, train_years, test_years),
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
        settings = load_settings()  # first, so a malformed tiers.json fails before the long run
        climate = pd.read_csv(CLIMATE_OUT)
        indices = pd.read_csv(CLIMATE_INDICES_FILE, parse_dates=["month"])
        labels = read_labels(LABELS_OUT)
        satellite = pd.read_csv(CCI_SM_FILE)
        seasonal = pd.read_csv(SEAS5_FILE)
        folds = year_blocks(labelled_years(labels))
        predictions = cross_validate(
            climate, indices, labels, predict_all_models, folds, satellite_soil=satellite, seasonal=seasonal
        )
        results = score(predictions, settings)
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
