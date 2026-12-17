"""Test a candidate input: the Random Forest with and without it, on the same rows.

One year-blocked cross-validation (as in `evaluation.py`) fits, per fold, the
forest on the current inputs (`random_forest`) and on the current inputs plus
the candidate (`random_forest+<candidate>`), with the same tuning grid and seed,
("current" is the forest's inputs for that season without the candidate),
and the historical rate as the skill reference. Both forests therefore predict
exactly the same rows.

Keep rule (decided for feature 22): the candidate is kept for a season only if
its overall Brier score is strictly lower than the current forest's for both the
moderate and the severe target of that season. A tie or a worse target drops it
for that season. Seasons are decided separately.

Writes `data/evaluation/extra_inputs.json` (tracked), keyed by candidate:
rerunning a candidate replaces only its own entry.

Both forests are built from the tables of every extra input the current forest
uses (for either season) plus the candidate's own, so "current" is the real
current model.

Run from `pipeline/`:  python -m dropre_pipeline.extra_inputs cci_sm_anomaly
"""

import argparse
import json
import sys
import time

import numpy as np
import pandas as pd

from dropre_pipeline import random_forest
from dropre_pipeline.baselines import KEYS, TARGETS, predict_baselines, read_labels, year_blocks
from dropre_pipeline.drought_labels import CLIMATE_OUT, LABELS_OUT
from dropre_pipeline.evaluation import (
    REFERENCE_MODEL,
    Predictor,
    _round,
    _write_json,
    cross_validate,
    labelled_years,
)
from dropre_pipeline.features import CANDIDATE_FEATURES
from dropre_pipeline.paths import CCI_SM_FILE, CLIMATE_INDICES_FILE, EVALUATION_DIR, SEAS5_FILE

RESULTS_OUT = EVALUATION_DIR / "extra_inputs.json"
CURRENT = random_forest.MODEL
# Candidate -> the table `build_features` needs to make it, and the argument it goes in.
INPUT_FILES = {"cci_sm_anomaly": CCI_SM_FILE, "seas5_rain_anomaly": SEAS5_FILE}
INPUT_ARGUMENTS = {"cci_sm_anomaly": "satellite_soil", "seas5_rain_anomaly": "seasonal"}


def with_model(candidate: str) -> str:
    return f"{CURRENT}+{candidate}"


def needed_inputs(candidate: str) -> list[str]:
    """`candidate` plus every extra input the current forest uses for either season."""
    used = {name for season in ("A", "B") for name in random_forest.rf_features(season) if name in INPUT_FILES}
    return sorted(used | {candidate})


def read_inputs(names: list[str]) -> dict[str, pd.DataFrame]:
    """The `build_features` keyword arguments for `names`. Raises OSError naming a missing table."""
    tables = {}
    for name in names:
        path = INPUT_FILES[name]
        if not path.exists():
            raise OSError(f"{path} is missing; it is needed for {name}")
        tables[INPUT_ARGUMENTS[name]] = pd.read_csv(path)
    return tables


def current_features(season: str, candidate: str) -> list[str]:
    """The forest's inputs for `season` without `candidate` (so a kept candidate can be retested)."""
    return [name for name in random_forest.rf_features(season) if name != candidate]


def comparison_predictor(candidate: str) -> Predictor:
    """Historical rate, the current forest and the forest with `candidate`, for one fold."""

    def predict(table: pd.DataFrame, train_years: set[int], test_years: set[int]) -> pd.DataFrame:
        baselines = predict_baselines(table, train_years, test_years)
        return pd.concat(
            [
                baselines[baselines["model"] == REFERENCE_MODEL],
                random_forest.predict_random_forest(
                    table, train_years, test_years, features=lambda season: current_features(season, candidate)
                ),
                random_forest.predict_random_forest(
                    table,
                    train_years,
                    test_years,
                    features=lambda season: current_features(season, candidate) + [candidate],
                    model=with_model(candidate),
                ),
            ],
            ignore_index=True,
        )

    return predict


def compare(predictions: pd.DataFrame, candidate: str) -> dict:
    """Per season: both forests' Brier and skill scores per target, and whether the candidate is kept.

    Raises ValueError when the models were not scored on the same rows.
    """
    models = {REFERENCE_MODEL: "reference", CURRENT: "current", with_model(candidate): "with"}
    wide = predictions[predictions["model"].isin(models)].pivot(
        index=KEYS + ["target"], columns="model", values="probability"
    )
    observed = predictions.drop_duplicates(KEYS + ["target"]).set_index(KEYS + ["target"])["observed"]
    if wide.isna().any().any() or set(wide.columns) != set(models):
        raise ValueError("the models were not scored on the same rows")
    wide = wide.rename(columns=models).join(observed)

    seasons = {}
    for season, rows in wide.groupby(level="season"):
        targets = {}
        for target in TARGETS:
            part = rows[rows.index.get_level_values("target") == target]
            y = part["observed"].to_numpy(dtype=float)
            brier = {name: float(np.mean((part[name].to_numpy(dtype=float) - y) ** 2)) for name in models.values()}
            reference = brier["reference"]
            targets[target] = {
                "n": len(part),
                "brier_current": brier["current"],
                "brier_with": brier["with"],
                "bss_current": 1 - brier["current"] / reference if reference > 0 else None,
                "bss_with": 1 - brier["with"] / reference if reference > 0 else None,
            }
        kept = all(t["n"] > 0 and t["brier_with"] < t["brier_current"] for t in targets.values())
        seasons[str(season)] = {
            "kept": bool(kept),
            "targets": {
                target: {key: value if key == "n" else _round(value) for key, value in scores.items()}
                for target, scores in targets.items()
            },
        }
    return {"seasons": seasons}


def write_entry(candidate: str, entry: dict, path=RESULTS_OUT) -> None:
    """Replace `candidate`'s entry in the results file, keeping the others."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[candidate] = entry
    _write_json(dict(sorted(data.items())), path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Test a candidate input for the Random Forest.")
    parser.add_argument("candidate", choices=CANDIDATE_FEATURES)
    args = parser.parse_args(argv)
    start = time.monotonic()
    try:
        inputs = read_inputs(needed_inputs(args.candidate))
        climate = pd.read_csv(CLIMATE_OUT)
        indices = pd.read_csv(CLIMATE_INDICES_FILE, parse_dates=["month"])
        labels = read_labels(LABELS_OUT)
        folds = year_blocks(labelled_years(labels))
        predictions = cross_validate(climate, indices, labels, comparison_predictor(args.candidate), folds, **inputs)
        entry = compare(predictions, args.candidate)
        write_entry(args.candidate, entry)
    except (OSError, ValueError, KeyError) as error:
        print(f"extra_inputs: failed: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {args.candidate} to {RESULTS_OUT}")
    print("Overall, out of sample (Brier, lower is better; BSS vs historical rate):")
    for season, result in entry["seasons"].items():
        for target, s in result["targets"].items():
            print(
                f"  Season {season}  {target:<8}  current {s['brier_current']:.4f} ({s['bss_current']:+.3f})  "
                f"with {s['brier_with']:.4f} ({s['bss_with']:+.3f})  n={s['n']}"
            )
        print(f"  Season {season}: {'KEPT' if result['kept'] else 'dropped'}")
    print(f"Took {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
