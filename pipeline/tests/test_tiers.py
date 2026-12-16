import json

import numpy as np
import pytest

from dropre_pipeline import tiers as tr

SETTINGS = {"tier_target": "moderate", "thresholds": {"Watch": 1.5, "Alert": 2.0, "Warning": 3.0}, "drought_call_tier": "Alert"}


# ---------- settings ----------


def write(tmp_path, settings) -> object:
    path = tmp_path / "tiers.json"
    path.write_text(json.dumps(settings), encoding="utf-8")
    return path


def test_shipped_settings_load() -> None:
    settings = tr.load_settings()
    assert settings["tier_target"] == "moderate"
    assert settings["drought_call_tier"] == "Alert"
    assert settings["thresholds"] == {"Watch": 1.5, "Alert": 2.0, "Warning": 3.0}


@pytest.mark.parametrize(
    "change",
    [
        {"tier_target": None},  # removed below
        {"thresholds": {"Watch": 1.5, "Alert": 2.0}},
        {"thresholds": {"Watch": 1.5, "Alert": 2.0, "Warning": 3.0, "Extreme": 4.0}},
        {"thresholds": {"Watch": 1.5, "Alert": 1.5, "Warning": 3.0}},
        {"thresholds": {"Watch": 2.0, "Alert": 1.5, "Warning": 3.0}},
        {"thresholds": {"Watch": 0, "Alert": 2.0, "Warning": 3.0}},
        {"thresholds": {"Watch": "1.5", "Alert": 2.0, "Warning": 3.0}},
        {"tier_target": "extreme"},
        {"drought_call_tier": "Normal"},
        {"drought_call_tier": "alert"},
    ],
)
def test_malformed_settings_raise(tmp_path, change) -> None:
    settings = {**SETTINGS, **change}
    if change == {"tier_target": None}:
        del settings["tier_target"]
    with pytest.raises(ValueError):
        tr.load_settings(write(tmp_path, settings))


def test_settings_must_be_an_object(tmp_path) -> None:
    with pytest.raises(ValueError, match="object"):
        tr.load_settings(write(tmp_path, [1, 2]))


# ---------- tiers ----------


def test_ratio_at_a_multiplier_gets_that_tier() -> None:
    reference = np.full(6, 0.1)
    probability = np.array([0.1, 0.1499, 0.15, 0.2, 0.3, 0.9])
    assert list(tr.assign_tiers(probability, reference, SETTINGS)) == [
        "Normal",
        "Normal",
        "Watch",
        "Alert",
        "Warning",
        "Warning",
    ]


def test_zero_district_rate_uses_season_rate() -> None:
    reference = tr.reference_rates([0.2, 0.0, 0.1], 0.05)
    assert list(reference) == [0.2, 0.05, 0.1]
    assert list(tr.reference_rates([0.0, 0.1], [0.3, 0.4])) == [0.3, 0.1]


def test_zero_district_and_season_rate_raise() -> None:
    with pytest.raises(ValueError, match="no tier reference"):
        tr.reference_rates([0.1, 0.0], [0.1, 0.0])


def test_calls_are_alert_and_warning_only() -> None:
    assert list(tr.is_drought_call(["Normal", "Watch", "Alert", "Warning"], SETTINGS)) == [False, False, True, True]
    watch = {**SETTINGS, "drought_call_tier": "Watch"}
    assert list(tr.is_drought_call(["Normal", "Watch"], watch)) == [False, True]


# ---------- skill ----------


def result(skill, scope="overall", model="m", season="A", target="moderate") -> dict:
    return {"model_version": model, "season": season, "target": target, "scope": scope, "brier_skill_score": skill}


@pytest.mark.parametrize(("skill", "expected"), [(0.01, True), (0.0, False), (-0.2, False), (None, False)])
def test_has_skill(skill, expected) -> None:
    results = [result(0.5, scope="district"), result(skill), result(0.5, season="B")]
    assert tr.has_skill(results, "m", "A", "moderate") is expected


def test_has_skill_needs_an_overall_result() -> None:
    with pytest.raises(ValueError, match="no overall result"):
        tr.has_skill([result(0.5, scope="district")], "m", "A", "moderate")
