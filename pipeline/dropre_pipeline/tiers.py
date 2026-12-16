"""Risk tiers, drought calls and the skill rule.

A probability gets a tier from its ratio to the district's historical rate for
the same season and target (the `historical_rate` baseline over the training
years). Where a district's rate is 0, the season-wide rate (the mean of all
districts' rates) is used instead. The multipliers and the tier that counts as a
drought call live in `pipeline/tiers.json`; they are provisional until agreed
with users.
"""

import json
import math
from pathlib import Path

import numpy as np

from dropre_pipeline.baselines import TARGETS
from dropre_pipeline.paths import TIERS_FILE

TIERS = ("Normal", "Watch", "Alert", "Warning")
NAMED_TIERS = TIERS[1:]
SETTINGS_KEYS = ("tier_target", "thresholds", "drought_call_tier")


def load_settings(path: Path = TIERS_FILE) -> dict:
    """Read and validate the tier settings. Raises ValueError when they are malformed."""
    with open(path, encoding="utf-8") as handle:
        settings = json.load(handle)
    if not isinstance(settings, dict):
        raise ValueError(f"{path}: expected a JSON object")
    missing = [key for key in SETTINGS_KEYS if key not in settings]
    if missing:
        raise ValueError(f"{path}: missing {', '.join(missing)}")
    thresholds = settings["thresholds"]
    if not isinstance(thresholds, dict) or set(thresholds) != set(NAMED_TIERS):
        raise ValueError(f"{path}: thresholds must name exactly {', '.join(NAMED_TIERS)}")
    multipliers = [thresholds[tier] for tier in NAMED_TIERS]
    valid_numbers = all(
        isinstance(m, (int, float)) and not isinstance(m, bool) and math.isfinite(m) and m > 0 for m in multipliers
    )
    if not valid_numbers or any(a >= b for a, b in zip(multipliers, multipliers[1:])):
        raise ValueError(f"{path}: multipliers must be positive and strictly increasing from Watch to Warning")
    if settings["tier_target"] not in TARGETS:
        raise ValueError(f"{path}: tier_target must be one of {', '.join(TARGETS)}")
    if settings["drought_call_tier"] not in NAMED_TIERS:
        raise ValueError(f"{path}: drought_call_tier must be one of {', '.join(NAMED_TIERS)}")
    return settings


def reference_rates(district_rate, season_rate) -> np.ndarray:
    """The district's historical rate, or the season-wide rate where the district's is 0.

    Raises ValueError where both are 0: no tier can be defined there.
    """
    district_rate = np.asarray(district_rate, dtype=float)
    season_rate = np.broadcast_to(np.asarray(season_rate, dtype=float), district_rate.shape)
    reference = np.where(district_rate > 0, district_rate, season_rate)
    if (reference <= 0).any():
        raise ValueError("historical rate is 0 for a district and for its whole season: no tier reference")
    return reference


def assign_tiers(probability, reference, settings: dict) -> np.ndarray:
    """Tier names: the highest tier whose multiplier is <= probability / reference, else Normal."""
    # Rounded so a ratio meant to sit exactly on a multiplier (0.15 / 0.1) is not lost to float error.
    ratio = np.round(np.asarray(probability, dtype=float) / np.asarray(reference, dtype=float), 9)
    tiers = np.full(ratio.shape, TIERS[0], dtype=object)
    for tier in NAMED_TIERS:
        tiers[ratio >= settings["thresholds"][tier]] = tier
    return tiers


def is_drought_call(tiers, settings: dict) -> np.ndarray:
    """True where the tier is at or above `drought_call_tier`."""
    rank = {tier: i for i, tier in enumerate(TIERS)}
    floor = rank[settings["drought_call_tier"]]
    return np.array([rank[tier] >= floor for tier in np.asarray(tiers, dtype=object)], dtype=bool)


def has_skill(results: list[dict], model: str, season: str, target: str) -> bool:
    """True when `model`'s overall Brier skill score for this season and target is above 0.

    A null skill score counts as no skill. Raises ValueError when there is no such result.
    """
    for result in results:
        if (
            result["model_version"] == model
            and result["season"] == season
            and result["target"] == target
            and result["scope"] == "overall"
        ):
            skill = result["brier_skill_score"]
            return skill is not None and skill > 0
    raise ValueError(f"no overall result for {model}, Season {season}, {target}")
