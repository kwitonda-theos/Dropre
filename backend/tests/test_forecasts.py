from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import MakeClient


def test_list_is_newest_first_and_skips_other_files(client: TestClient) -> None:
    resp = client.get("/forecasts")
    assert resp.status_code == 200
    assert resp.json() == [
        {
            "year": 2027,
            "season": "B",
            "issue_date": "2027-02-28",
            "model_version": "def456",
            "data_as_of": "2027-01-31",
            "created_at": "2027-02-28T06:00:00Z",
        },
        {
            "year": 2026,
            "season": "A",
            "issue_date": "2026-08-31",
            "model_version": "abc123",
            "data_as_of": "2026-07-31",
            "created_at": "2026-08-31T06:00:00Z",
        },
    ]


def test_list_is_empty_without_forecasts(tmp_path: Path, make_client: MakeClient) -> None:
    (tmp_path / "forecasts").mkdir()
    (tmp_path / "forecasts" / ".gitkeep").touch()
    assert make_client(tmp_path).get("/forecasts").json() == []


def test_list_is_empty_without_folder(tmp_path: Path, make_client: MakeClient) -> None:
    assert make_client(tmp_path).get("/forecasts").json() == []


def test_get_forecast_rows(client: TestClient) -> None:
    resp = client.get("/forecasts/2026/A/2026-08-31")
    assert resp.status_code == 200
    body = resp.json()
    assert body["model_version"] == "abc123"
    assert body["data_as_of"] == "2026-07-31"
    assert body["rows"] == [
        {
            "district": "Bugesera",
            "target": "moderate",
            "probability": 0.31,
            "prob_low": 0.2,
            "prob_high": 0.45,
            "historical_rate": 0.15,
            "has_skill": True,
            "tier": "Alert",
        },
        {
            "district": "Bugesera",
            "target": "severe",
            "probability": 0.05,
            "prob_low": 0.01,
            "prob_high": 0.1,
            "historical_rate": 0.06,
            "has_skill": False,
            "tier": "Normal",
        },
    ]


def test_missing_forecast_is_404(client: TestClient) -> None:
    resp = client.get("/forecasts/2026/B/2026-08-31")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Forecast not found"}


def test_invalid_path_values_are_422(client: TestClient) -> None:
    assert client.get("/forecasts/2026/C/2026-08-31").status_code == 422
    assert client.get("/forecasts/2026/A/31-08-2026").status_code == 422
    assert client.get("/forecasts/abc/A/2026-08-31").status_code == 422


def test_malformed_file_is_500(data_copy: Path, make_client: MakeClient) -> None:
    path = data_copy / "forecasts" / "forecast_2026A_2026-08-31.csv"
    path.write_text(path.read_text().replace("Alert", "Panic"))
    client = make_client(data_copy)
    for url in ("/forecasts", "/forecasts/2026/A/2026-08-31"):
        resp = client.get(url)
        assert resp.status_code == 500
        assert resp.json() == {"detail": "Forecast file is unreadable"}


def test_inconsistent_metadata_is_500(data_copy: Path, make_client: MakeClient) -> None:
    path = data_copy / "forecasts" / "forecast_2026A_2026-08-31.csv"
    lines = path.read_text().splitlines()
    lines[2] = lines[2].replace("abc123", "zzz999")
    path.write_text("\n".join(lines) + "\n")
    assert make_client(data_copy).get("/forecasts/2026/A/2026-08-31").status_code == 500


def test_empty_file_is_500(data_copy: Path, make_client: MakeClient) -> None:
    (data_copy / "forecasts" / "forecast_2026A_2026-08-31.csv").write_text("")
    assert make_client(data_copy).get("/forecasts/2026/A/2026-08-31").status_code == 500
