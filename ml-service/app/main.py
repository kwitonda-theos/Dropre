"""Dropre ML service: loads the trained drought model and serves predictions."""

from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, Field

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "model.joblib"

app = FastAPI(title="Dropre ML Service", version="0.1.0")


class PredictRequest(BaseModel):
    district: str = Field(..., examples=["Bugesera"])
    season: str = Field(..., examples=["2026B"])
    features: dict[str, float] = Field(default_factory=dict)


class PredictResponse(BaseModel):
    district: str
    season: str
    drought_probability: float
    model_version: str


@app.get("/health")
def health() -> dict[str, str | bool]:
    return {"status": "ok", "service": "ml-service", "model_loaded": MODEL_PATH.exists()}


@app.get("/model-info")
def model_info() -> dict[str, str | bool]:
    return {"model_path": str(MODEL_PATH.name), "loaded": MODEL_PATH.exists(), "version": "stub"}


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest) -> PredictResponse:
    # Stub until the model is trained (see build-plan): always returns 0.0.
    return PredictResponse(
        district=req.district,
        season=req.season,
        drought_probability=0.0,
        model_version="stub",
    )
