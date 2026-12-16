"""District names, boundaries, vulnerability and monthly climate."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError, field_validator

from app.data import get_data_dir, read_csv, unreadable

# Copied from pipeline/dropre_pipeline/reported_events.py: backend and pipeline share no code.
PROVINCES: dict[str, tuple[str, ...]] = {
    "Eastern": ("Bugesera", "Gatsibo", "Kayonza", "Kirehe", "Ngoma", "Nyagatare", "Rwamagana"),
    "Northern": ("Burera", "Gakenke", "Gicumbi", "Musanze", "Rulindo"),
    "Southern": ("Gisagara", "Huye", "Kamonyi", "Muhanga", "Nyamagabe", "Nyanza", "Nyaruguru", "Ruhango"),
    "Western": ("Karongi", "Ngororero", "Nyabihu", "Nyamasheke", "Rubavu", "Rusizi", "Rutsiro"),
    "Kigali City": ("Gasabo", "Kicukiro", "Nyarugenge"),
}
PROVINCE_OF = {name: province for province, names in PROVINCES.items() for name in names}

BOUNDARIES_FILE = Path("boundaries") / "geoBoundaries-RWA-ADM2.geojson"
VULNERABILITY_FILE = Path("processed") / "vulnerability_district.csv"
CLIMATE_FILE = Path("processed") / "climate_district_monthly.csv"


class District(BaseModel):
    name: str
    province: str


class Vulnerability(BaseModel):
    season: Literal["A", "B"]
    # Atlas values are null where the atlas does not publish them (Rwamagana B).
    very_high_pct: float | None
    high_pct: float | None
    moderate_pct: float | None
    low_pct: float | None
    very_low_pct: float | None
    drought_susceptibility_share: float | None
    irrigating_farmers_share: float
    irrigation_sas_year: int
    main_crops: list[str]
    atlas_year: int

    @field_validator(
        "very_high_pct", "high_pct", "moderate_pct", "low_pct", "very_low_pct", "drought_susceptibility_share",
        mode="before",
    )
    @classmethod
    def empty_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("main_crops", mode="before")
    @classmethod
    def split_crops(cls, value: object) -> object:
        return [crop for crop in value.split(";") if crop] if isinstance(value, str) else value


class ClimateMonth(BaseModel):
    year: int
    month: int
    rain_mm: float | None
    temp_c: float | None
    rh_pct: float | None
    vpd_kpa: float | None
    soil_m3_l1: float | None
    soil_m3_l2: float | None

    @field_validator("rain_mm", "temp_c", "rh_pct", "vpd_kpa", "soil_m3_l1", "soil_m3_l2", mode="before")
    @classmethod
    def empty_is_none(cls, value: object) -> object:
        return None if value == "" else value


router = APIRouter(prefix="/districts", tags=["districts"])


def known_district(district: str) -> str:
    if district not in PROVINCE_OF:
        raise HTTPException(status_code=404, detail="Unknown district")
    return district


def district_rows(path: Path, what: str, district: str) -> list[dict[str, str]]:
    try:
        return [row for row in read_csv(path, what) if row["district"] == district]
    except KeyError as exc:
        raise unreadable(what) from exc


@router.get("")
def list_districts() -> list[District]:
    return [District(name=name, province=PROVINCE_OF[name]) for name in sorted(PROVINCE_OF)]


@router.get("/boundaries", response_class=FileResponse)
def boundaries(data_dir: Annotated[Path, Depends(get_data_dir)]) -> FileResponse:
    path = data_dir / BOUNDARIES_FILE
    if not path.is_file():
        raise unreadable("Boundaries file")
    return FileResponse(path, media_type="application/geo+json")


@router.get("/{district}/vulnerability")
def vulnerability(
    district: Annotated[str, Depends(known_district)],
    data_dir: Annotated[Path, Depends(get_data_dir)],
) -> list[Vulnerability]:
    what = "Vulnerability file"
    try:
        return [Vulnerability.model_validate(row) for row in district_rows(data_dir / VULNERABILITY_FILE, what, district)]
    except ValidationError as exc:
        raise unreadable(what) from exc


@router.get("/{district}/climate")
def climate(
    district: Annotated[str, Depends(known_district)],
    data_dir: Annotated[Path, Depends(get_data_dir)],
    months: Annotated[int, Query(ge=1, le=600)] = 12,
) -> list[ClimateMonth]:
    what = "Climate file"
    try:
        rows = [ClimateMonth.model_validate(row) for row in district_rows(data_dir / CLIMATE_FILE, what, district)]
    except ValidationError as exc:
        raise unreadable(what) from exc
    rows.sort(key=lambda row: (row.year, row.month))
    return rows[-months:]
