from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import MakeClient


def keys(body: dict) -> list[tuple]:
    return [(r["scope"], r["model_version"], r["season"], r["target"], r["district"]) for r in body["results"]]


def test_no_filters_returns_everything(client: TestClient) -> None:
    body = client.get("/evaluation").json()
    assert body["reference_model"] == "historical_rate"
    assert body["split"]["scheme"] == "year_blocks"
    assert body["split"]["folds"][0] == [1981, 1982, 1983, 1984, 1985]
    assert len(body["results"]) == 5
    overall = body["results"][0]
    assert overall["reliability_bins"][0]["bin_low"] == 0.0
    assert set(overall["pr_curve"][0]) == {"recall", "precision"}


def test_each_filter(client: TestClient) -> None:
    assert len(client.get("/evaluation", params={"scope": "overall"}).json()["results"]) == 2
    assert len(client.get("/evaluation", params={"season": "B"}).json()["results"]) == 2
    assert len(client.get("/evaluation", params={"target": "severe"}).json()["results"]) == 1
    assert len(client.get("/evaluation", params={"model_version": "persistence"}).json()["results"]) == 1
    assert keys(client.get("/evaluation", params={"district": "Bugesera"}).json()) == [
        ("district", "random_forest_calibrated", "A", "moderate", "Bugesera")
    ]


def test_filters_combine(client: TestClient) -> None:
    params = {"scope": "overall", "season": "A", "model_version": "random_forest_calibrated"}
    assert keys(client.get("/evaluation", params=params).json()) == [
        ("overall", "random_forest_calibrated", "A", "moderate", None)
    ]
    assert client.get("/evaluation", params={"scope": "decade", "season": "B"}).json()["results"] == []


def test_invalid_filters_are_422(client: TestClient) -> None:
    for params in ({"scope": "province"}, {"season": "C"}, {"target": "extreme"}):
        assert client.get("/evaluation", params=params).status_code == 422


def test_unknown_district_is_404(client: TestClient) -> None:
    resp = client.get("/evaluation", params={"district": "Atlantis"})
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Unknown district"}


def test_missing_or_malformed_file_is_500(data_copy: Path, make_client: MakeClient) -> None:
    path = data_copy / "evaluation" / "evaluation_results.json"
    client = make_client(data_copy)
    path.write_text("{not json")
    assert client.get("/evaluation").json() == {"detail": "Evaluation file is unreadable"}
    path.write_text('{"split": {}, "results": []}')
    assert client.get("/evaluation").status_code == 500
    path.unlink()
    resp = client.get("/evaluation")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Evaluation file is unreadable"}
