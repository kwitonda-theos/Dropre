"""Forecasts archived by the pipeline, served exactly as issued."""

import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam
from pydantic import BaseModel, ValidationError

from app.data import get_data_dir, read_csv, unreadable

FILE_PATTERN = re.compile(r"^forecast_(\d{4})([AB])_(\d{4}-\d{2}-\d{2})\.csv$")
WHAT = "Forecast file"

Season = Literal["A", "B"]


class ForecastSummary(BaseModel):
    year: int
    season: Season
    issue_date: date
    model_version: str
    data_as_of: date
    created_at: str


class ForecastRow(BaseModel):
    district: str
    target: Literal["moderate", "severe"]
    probability: float
    prob_low: float
    prob_high: float
    historical_rate: float
    has_skill: bool
    tier: Literal["Normal", "Watch", "Alert", "Warning"]


class Forecast(ForecastSummary):
    rows: list[ForecastRow]


router = APIRouter(prefix="/forecasts", tags=["forecasts"])


def forecasts_dir(data_dir: Path) -> Path:
    return data_dir / "forecasts"


def load_forecast(path: Path, year: int, season: str, issue_date: str) -> Forecast:
    records = read_csv(path, WHAT)
    if not records:
        raise unreadable(WHAT)
    first = records[0]
    try:
        rows = [ForecastRow.model_validate(record) for record in records]
        forecast = Forecast(
            year=year,
            season=season,
            issue_date=issue_date,
            model_version=first["model_version"],
            data_as_of=first["data_as_of"],
            created_at=first["created_at"],
            rows=rows,
        )
    except (KeyError, ValidationError) as exc:
        raise unreadable(WHAT) from exc
    keys = {(r["year"], r["season"], r["issue_date"], r["model_version"], r["data_as_of"]) for r in records}
    if keys != {(str(year), season, issue_date, forecast.model_version, first["data_as_of"])}:
        raise unreadable(WHAT)
    return forecast


@router.get("")
def list_forecasts(data_dir: Annotated[Path, Depends(get_data_dir)]) -> list[ForecastSummary]:
    folder = forecasts_dir(data_dir)
    summaries = []
    for path in sorted(folder.glob("forecast_*.csv")) if folder.is_dir() else []:
        match = FILE_PATTERN.match(path.name)
        if match:
            year, season, issued = match.groups()
            forecast = load_forecast(path, int(year), season, issued)
            summaries.append(ForecastSummary(**forecast.model_dump(exclude={"rows"})))
    summaries.sort(key=lambda s: (s.issue_date, s.year, s.season), reverse=True)
    return summaries


@router.get("/{year}/{season}/{issue_date}")
def get_forecast(
    year: Annotated[int, PathParam(ge=1000, le=9999)],
    season: Season,
    issue_date: date,
    data_dir: Annotated[Path, Depends(get_data_dir)],
) -> Forecast:
    issued = f"{issue_date:%Y-%m-%d}"
    path = forecasts_dir(data_dir) / f"forecast_{year}{season}_{issued}.csv"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Forecast not found")
    return load_forecast(path, year, season, issued)
