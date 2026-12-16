"""Cross-validated evaluation results written by the pipeline."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError

from app.data import get_data_dir, read_json, unreadable
from app.districts import PROVINCE_OF

RESULTS_FILE = Path("evaluation") / "evaluation_results.json"
WHAT = "Evaluation file"

Scope = Literal["overall", "decade", "district"]
Season = Literal["A", "B"]
Target = Literal["moderate", "severe"]


class Split(BaseModel):
    scheme: str
    block_years: int
    folds: list[list[int]]


class ReliabilityBin(BaseModel):
    bin_low: float
    bin_high: float
    count: int
    mean_forecast: float
    observed_frequency: float


class PrPoint(BaseModel):
    recall: float
    precision: float


class EvaluationResult(BaseModel):
    model_version: str
    season: Season
    target: Target
    scope: Scope
    district: str | None
    decade: int | None
    test_years: list[int]
    n: int
    n_events: int
    brier: float
    brier_skill_score: float
    baseline: str
    reliability_bins: list[ReliabilityBin] | None
    average_precision: float | None
    base_rate: float
    pr_curve: list[PrPoint] | None
    hits: int
    misses: int
    false_alarms: int
    correct_negatives: int


class Evaluation(BaseModel):
    split: Split
    reference_model: str
    results: list[EvaluationResult]


router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get("")
def evaluation(
    data_dir: Annotated[Path, Depends(get_data_dir)],
    scope: Scope | None = None,
    season: Season | None = None,
    target: Target | None = None,
    model_version: str | None = None,
    district: str | None = None,
) -> Evaluation:
    if district is not None and district not in PROVINCE_OF:
        raise HTTPException(status_code=404, detail="Unknown district")
    try:
        data = Evaluation.model_validate(read_json(data_dir / RESULTS_FILE, WHAT))
    except ValidationError as exc:
        raise unreadable(WHAT) from exc
    wanted = {"scope": scope, "season": season, "target": target, "model_version": model_version, "district": district}
    filters = {key: value for key, value in wanted.items() if value is not None}
    data.results = [r for r in data.results if all(getattr(r, k) == v for k, v in filters.items())]
    return data
