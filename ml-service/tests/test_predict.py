from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    assert client.get("/health").json()["status"] == "ok"


def test_predict_stub() -> None:
    resp = client.post("/predict", json={"district": "Bugesera", "season": "2026B"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["district"] == "Bugesera"
    assert 0.0 <= body["drought_probability"] <= 1.0
