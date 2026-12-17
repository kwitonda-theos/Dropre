import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import baselines as bl
from dropre_pipeline import extra_inputs as ei
from dropre_pipeline import features as ft
from dropre_pipeline import random_forest as rf

CANDIDATE = "cci_sm_anomaly"
WITH = ei.with_model(CANDIDATE)


def predictions(errors: dict[tuple[str, str, str], float], n: int = 10) -> pd.DataFrame:
    """Long predictions where every row of (model, season, target) is off by the given amount.

    Observed is 0 on every row, so Brier = error ** 2. The reference is off by 0.5.
    """
    rows = []
    for season in ("A", "B"):
        for target in bl.TARGETS:
            for i in range(n):
                for model in (bl.BASELINES[0], ei.CURRENT, WITH):
                    error = 0.5 if model == bl.BASELINES[0] else errors[(model, season, target)]
                    rows.append((f"D{i}", season, 2000, target, model, error, 0))
    return pd.DataFrame(rows, columns=bl.KEYS + ["target", "model", "probability", "observed"])


def errors_for(with_a: tuple[float, float], with_b: tuple[float, float]) -> dict:
    out = {}
    for season, values in (("A", with_a), ("B", with_b)):
        for target, value in zip(bl.TARGETS, values):
            out[(ei.CURRENT, season, target)] = 0.3
            out[(WITH, season, target)] = value
    return out


def test_kept_only_when_both_targets_improve_per_season() -> None:
    result = ei.compare(predictions(errors_for((0.2, 0.25), (0.2, 0.4))), CANDIDATE)
    assert result["seasons"]["A"]["kept"] is True
    assert result["seasons"]["B"]["kept"] is False  # severe got worse


def test_tie_or_both_worse_drops() -> None:
    result = ei.compare(predictions(errors_for((0.3, 0.2), (0.4, 0.4))), CANDIDATE)
    assert result["seasons"]["A"]["kept"] is False  # moderate tied
    assert result["seasons"]["B"]["kept"] is False


def test_scores_and_skill() -> None:
    result = ei.compare(predictions(errors_for((0.2, 0.2), (0.2, 0.2))), CANDIDATE)
    moderate = result["seasons"]["A"]["targets"]["moderate"]
    assert moderate == {
        "n": 10,
        "brier_current": pytest.approx(0.09),
        "brier_with": pytest.approx(0.04),
        "bss_current": pytest.approx(1 - 0.09 / 0.25),
        "bss_with": pytest.approx(1 - 0.04 / 0.25),
    }


def test_rows_must_match() -> None:
    df = predictions(errors_for((0.2, 0.2), (0.2, 0.2)))
    df = df.drop(df[(df["model"] == WITH)].index[:1])
    with pytest.raises(ValueError, match="same rows"):
        ei.compare(df, CANDIDATE)


def test_write_entry_replaces_only_its_candidate(tmp_path: Path) -> None:
    path = tmp_path / "extra_inputs.json"
    path.write_text(json.dumps({"other": {"seasons": {}}, CANDIDATE: {"old": True}}), encoding="utf-8")
    ei.write_entry(CANDIDATE, {"seasons": {"A": {"kept": False}}}, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"other": {"seasons": {}}, CANDIDATE: {"seasons": {"A": {"kept": False}}}}


def test_predictor_gives_reference_and_both_forests_on_the_same_rows(monkeypatch) -> None:
    monkeypatch.setattr(rf, "N_ESTIMATORS", 20)
    monkeypatch.setattr(rf, "PARAM_GRID", {"min_samples_leaf": [2, 10]})
    rng = np.random.default_rng(0)
    rows = [(d, s, y) for d in ("Bugesera", "Kayonza") for s in ("A", "B") for y in range(1990, 2010)]
    table = pd.DataFrame(rows, columns=bl.KEYS)
    for name in ft.FEATURE_NAMES + ft.CANDIDATE_FEATURES:
        table[name] = rng.normal(0, 1, size=len(table))
    noise = rng.normal(0, 0.7, size=len(table))
    for target, label in bl.TARGETS.items():
        table[label] = pd.array(table["prev_season_spi"] + noise < (-0.5 if target == "moderate" else -1.0), dtype="boolean")
    out = ei.comparison_predictor(CANDIDATE)(table, set(range(1990, 2005)), set(range(2005, 2010)))
    assert set(out["model"]) == {bl.BASELINES[0], ei.CURRENT, WITH}
    keys = {m: set(map(tuple, rows[bl.KEYS + ["target"]].values)) for m, rows in out.groupby("model")}
    assert keys[ei.CURRENT] == keys[WITH] == keys[bl.BASELINES[0]]
    result = ei.compare(out, CANDIDATE)
    assert set(result["seasons"]) == {"A", "B"}


def test_main_fails_cleanly_without_candidate_table(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setattr(ei, "INPUT_FILES", {CANDIDATE: tmp_path / "missing.csv"})
    monkeypatch.setattr(ei, "RESULTS_OUT", tmp_path / "extra_inputs.json")
    assert ei.main([CANDIDATE]) == 1
    assert "extra_inputs: failed" in capsys.readouterr().err
    assert not (tmp_path / "extra_inputs.json").exists()


def test_unknown_candidate_is_refused() -> None:
    with pytest.raises(SystemExit):
        ei.main(["not_a_feature"])


def test_needed_inputs_include_the_current_forests_extras(monkeypatch) -> None:
    monkeypatch.setattr(rf, "KEPT_EXTRA_FEATURES", {"A": [], "B": ["cci_sm_anomaly"]})
    assert ei.needed_inputs("seas5_rain_anomaly") == ["cci_sm_anomaly", "seas5_rain_anomaly"]
    assert ei.needed_inputs("cci_sm_anomaly") == ["cci_sm_anomaly"]
    monkeypatch.setattr(rf, "KEPT_EXTRA_FEATURES", {"A": [], "B": []})
    assert ei.needed_inputs("seas5_rain_anomaly") == ["seas5_rain_anomaly"]


def test_season_b_current_forest_includes_cci_when_testing_seas5() -> None:
    assert "cci_sm_anomaly" in ei.current_features("B", "seas5_rain_anomaly")
    assert "seas5_rain_anomaly" not in ei.current_features("B", "seas5_rain_anomaly")
    assert "cci_sm_anomaly" not in ei.current_features("A", "seas5_rain_anomaly")


def test_main_passes_every_needed_table(monkeypatch, tmp_path: Path) -> None:
    cci_file, seas5_file = tmp_path / "cci.csv", tmp_path / "seas5.csv"
    pd.DataFrame({"x": [1]}).to_csv(cci_file, index=False)
    pd.DataFrame({"y": [2]}).to_csv(seas5_file, index=False)
    monkeypatch.setattr(ei, "INPUT_FILES", {"cci_sm_anomaly": cci_file, "seas5_rain_anomaly": seas5_file})
    monkeypatch.setattr(rf, "KEPT_EXTRA_FEATURES", {"A": [], "B": ["cci_sm_anomaly"]})
    inputs = ei.read_inputs(ei.needed_inputs("seas5_rain_anomaly"))
    assert set(inputs) == {"satellite_soil", "seasonal"}
    assert inputs["satellite_soil"]["x"].tolist() == [1] and inputs["seasonal"]["y"].tolist() == [2]


@pytest.mark.parametrize("missing", ["cci_sm_anomaly", "seas5_rain_anomaly"])
def test_main_fails_when_a_needed_table_is_missing(monkeypatch, tmp_path: Path, capsys, missing: str) -> None:
    files = {name: tmp_path / f"{name}.csv" for name in ("cci_sm_anomaly", "seas5_rain_anomaly")}
    for name, path in files.items():
        if name != missing:
            pd.DataFrame({"x": [1]}).to_csv(path, index=False)
    monkeypatch.setattr(ei, "INPUT_FILES", files)
    monkeypatch.setattr(ei, "RESULTS_OUT", tmp_path / "extra_inputs.json")
    monkeypatch.setattr(rf, "KEPT_EXTRA_FEATURES", {"A": [], "B": ["cci_sm_anomaly"]})
    assert ei.main(["seas5_rain_anomaly"]) == 1
    err = capsys.readouterr().err
    assert "extra_inputs: failed" in err and files[missing].name in err
    assert not (tmp_path / "extra_inputs.json").exists()
