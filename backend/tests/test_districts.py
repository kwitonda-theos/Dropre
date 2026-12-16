import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.districts import PROVINCE_OF
from tests.conftest import MakeClient

REAL_BOUNDARIES = Path(__file__).resolve().parents[2] / "data" / "boundaries" / "geoBoundaries-RWA-ADM2.geojson"


def test_district_names_match_the_tracked_boundaries() -> None:
    features = json.loads(REAL_BOUNDARIES.read_text(encoding="utf-8"))["features"]
    assert sorted(f["properties"]["shapeName"] for f in features) == sorted(PROVINCE_OF)


def test_list_districts(client: TestClient) -> None:
    body = client.get("/districts").json()
    assert len(body) == 30
    assert body[0] == {"name": "Bugesera", "province": "Eastern"}
    assert [d["name"] for d in body] == sorted(d["name"] for d in body)
    assert {"name": "Nyarugenge", "province": "Kigali City"} in body


def test_boundaries_are_served_unchanged_and_gzipped(client: TestClient) -> None:
    resp = client.get("/districts/boundaries", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/geo+json"
    assert resp.headers["content-encoding"] == "gzip"
    assert resp.json()["features"][0]["properties"]["shapeName"] == "Bugesera"


def test_missing_boundaries_is_500(data_copy: Path, make_client: MakeClient) -> None:
    (data_copy / "boundaries" / "geoBoundaries-RWA-ADM2.geojson").unlink()
    resp = make_client(data_copy).get("/districts/boundaries")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Boundaries file is unreadable"}


def test_vulnerability(client: TestClient) -> None:
    body = client.get("/districts/Bugesera/vulnerability").json()
    assert [row["season"] for row in body] == ["A", "B"]
    assert body[1]["high_pct"] == 56.0
    assert body[1]["main_crops"] == ["beans", "sorghum", "banana"]
    assert body[0]["irrigation_sas_year"] == 2025
    assert body[0]["atlas_year"] == 2015


def test_unpublished_atlas_values_are_null(client: TestClient) -> None:
    [row] = client.get("/districts/Rwamagana/vulnerability").json()
    assert row["high_pct"] is None
    assert row["drought_susceptibility_share"] is None
    assert row["irrigating_farmers_share"] == 0.1525


def test_unknown_district_is_404(client: TestClient) -> None:
    for url in ("/districts/Atlantis/vulnerability", "/districts/bugesera/climate"):
        resp = client.get(url)
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Unknown district"}


def test_climate_returns_last_months_oldest_first(client: TestClient) -> None:
    body = client.get("/districts/Bugesera/climate", params={"months": 3}).json()
    assert [(row["year"], row["month"]) for row in body] == [(2025, 1), (2025, 2), (2025, 3)]
    assert body[-1]["rain_mm"] == 84.001
    assert body[-1]["soil_m3_l2"] is None
    assert set(body[0]) == {"year", "month", "rain_mm", "temp_c", "rh_pct", "vpd_kpa", "soil_m3_l1", "soil_m3_l2"}


def test_climate_defaults_to_twelve_months(client: TestClient) -> None:
    assert len(client.get("/districts/Bugesera/climate").json()) == 5


def test_climate_months_out_of_range_is_422(client: TestClient) -> None:
    assert client.get("/districts/Bugesera/climate", params={"months": 0}).status_code == 422
    assert client.get("/districts/Bugesera/climate", params={"months": 601}).status_code == 422


def test_missing_data_files_are_500(data_copy: Path, make_client: MakeClient) -> None:
    (data_copy / "processed" / "vulnerability_district.csv").unlink()
    (data_copy / "processed" / "climate_district_monthly.csv").write_text("district,year\nBugesera,x\n")
    client = make_client(data_copy)
    assert client.get("/districts/Bugesera/vulnerability").json() == {"detail": "Vulnerability file is unreadable"}
    resp = client.get("/districts/Bugesera/climate")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Climate file is unreadable"}
