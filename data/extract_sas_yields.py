#!/usr/bin/env python3
"""Build a district crop-yield table from NISR's Seasonal Agricultural Survey.

Downloads the Excel tables NISR publishes for each survey year (2017 onwards)
and reads the district tables for Seasons A and B: average yield, harvested
area and production. Season C is dry-season cropping and is skipped.

NISR names Season A after the year it ends, so NISR "2019 Season A" (sown
September 2018) is written here as season A, year 2018, to match
drought_labels_season.csv. Season B keeps its year.

Earlier surveys (2013-2016) publish yields by land stratum only, not by
district, so they are not read.

Needs: pandas, python-calamine  (pip install pandas python-calamine)

Example
    python data/extract_sas_yields.py

Output columns: district, season, year, sas_year, crop, yield_kg_ha,
                harvested_ha, production_t
  year       calendar year of the rains, as in the drought labels
  sas_year   year in NISR's name for the survey
  A blank cell means the survey did not publish that value. 2017 has no
  harvested area.
"""
import argparse
import csv
import re
import sys
import urllib.request
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent

BASE_URL = "https://statistics.gov.rw/sites/default/files/documents/"
WORKBOOKS = {
    2017: "2025-06/USAS%202017%20Tables.xls",
    2018: "2025-06/2018%20Annual%20Tables_Final%20%281%29.xlsx",
    2019: "2024-10/SAS%202019%20_Annual%20report%20_Tables.xlsx",
    2020: "2024-10/USAS%202020%20_Final_Tables.xlsx",
    2021: "2024-10/SAS%202021_Tables.xlsx",
    2022: "2026-09/SAS%202022_Tables_0.xlsx",
    2023: "2024-10/SAS%202023_Annual%20Tables%20%283%29.xlsx",
    2024: "2025-02/SAS%202024_Annual%20Tables.xlsx",
    2025: "2025-12/SAS%202025_Annual%20Tables.xlsx",
}

DISTRICTS = [
    "Bugesera", "Burera", "Gakenke", "Gasabo", "Gatsibo", "Gicumbi", "Gisagara", "Huye",
    "Kamonyi", "Karongi", "Kayonza", "Kicukiro", "Kirehe", "Muhanga", "Musanze", "Ngoma",
    "Ngororero", "Nyabihu", "Nyagatare", "Nyamagabe", "Nyamasheke", "Nyanza", "Nyarugenge",
    "Nyaruguru", "Rubavu", "Ruhango", "Rulindo", "Rusizi", "Rutsiro", "Rwamagana",
]
DISTRICT_BY_KEY = {name.lower(): name for name in DISTRICTS}

# Keys are headers reduced to letters only; spellings differ between years.
CROPS = {
    "maize": "maize",
    "sorghum": "sorghum",
    "paddyrice": "paddy_rice",
    "wheat": "wheat",
    "cassava": "cassava",
    "sweetpotato": "sweet_potato",
    "sweetpotatoes": "sweet_potato",
    "irishpotato": "irish_potato",
    "irishpotatoes": "irish_potato",
    "yamstaro": "yams_taro",
    "yarmstaro": "yams_taro",
    "yarmtaro": "yams_taro",
    "banana": "banana",
    "bananas": "banana",
    "bean": "beans",
    "beans": "beans",
    "bushbean": "bush_beans",
    "bushbeans": "bush_beans",
    "climbingbean": "climbing_beans",
    "climbingbeans": "climbing_beans",
    "pea": "peas",
    "peas": "peas",
    "groundnut": "groundnuts",
    "groundnuts": "groundnuts",
    "soybean": "soybeans",
    "soyabean": "soybeans",
    "soyabeans": "soybeans",
    "vegetables": "vegetables",
    "fruits": "fruits",
}

MEASURES = ("yield_kg_ha", "harvested_ha", "production_t")

# 2019 onwards: one sheet per table, districts down the side.
TITLE = re.compile(
    r"(?:season\s*(?P<s1>[AB])\s*20\d\d|20\d\d\s*season\s*(?P<s2>[AB]))\s*_\s*"
    r"(?P<what>harvested area|average yield|crop production) by crop type (?:per|and) district",
    re.IGNORECASE,
)
TITLE_MEASURE = {
    "average yield": "yield_kg_ha",
    "harvested area": "harvested_ha",
    "crop production": "production_t",
}

# 2017 and 2018: districts across the top, in these appendix sheets.
APPENDIX_SHEETS = {
    2017: ["Appendix"],
    2018: ["Appendix 4", "Appendix 5", "Appendix 6", "Appendix 7", "Appendix 9", "Appendix 10"],
}


def letters(value: object) -> str:
    return re.sub(r"[^a-z]", "", str(value).lower())


def district_of(value: object) -> str | None:
    return DISTRICT_BY_KEY.get(str(value).strip().lower())


def number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value)
    text = str(value).strip().replace(",", "")
    try:
        return float(text) if text and text.lower() != "nan" else None
    except ValueError:
        return None  # "-" marks no value


def download(year: int, folder: Path) -> Path:
    url = BASE_URL + WORKBOOKS[year]
    path = folder / f"sas_{year}{Path(url).suffix}"
    if path.exists():
        return path
    print(f"downloading {year} ...", file=sys.stderr)
    request = urllib.request.Request(url, headers={"User-Agent": "data-download-script"})
    with urllib.request.urlopen(request, timeout=300) as response:
        content = response.read()
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def read_wide(book: dict[str, pd.DataFrame]) -> dict[tuple, float]:
    """Return {(season, measure, district, crop): value} from 2019+ workbooks."""
    values: dict[tuple, float] = {}
    seen: set[tuple[str, str]] = set()
    for sheet, frame in book.items():
        rows = frame.values.tolist()
        # Some sheets leave blank columns to the left of the table.
        side = max(range(frame.shape[1]), key=lambda i: sum(district_of(row[i]) is not None for row in rows), default=0)
        names = [district_of(row[side]) if row else None for row in rows]
        if len(set(names) - {None}) < len(DISTRICTS):
            continue  # contents pages repeat the titles but hold no data
        top = " ".join(str(cell) for row in rows[:6] for cell in row if isinstance(cell, str))
        match = TITLE.search(top)
        if not match:
            continue
        table = ((match["s1"] or match["s2"]).upper(), TITLE_MEASURE[match["what"].lower()])
        if table in seen:
            raise ValueError(f"two sheets hold {table}; second is {sheet!r}")
        seen.add(table)
        header = next(row for row in rows if "maize" in [letters(cell) for cell in row])
        columns = {i: CROPS[letters(cell)] for i, cell in enumerate(header) if letters(cell) in CROPS}
        for row, name in zip(rows, names):
            if name is None:
                continue
            for i, crop in columns.items():
                value = number(row[i])
                if value is not None:
                    values[(*table, name, crop)] = value
    expected = {(season, measure) for season in "AB" for measure in MEASURES}
    if seen != expected:
        raise ValueError(f"tables not found: {sorted(expected - seen)}")
    return values


def read_appendix(book: dict[str, pd.DataFrame], year: int) -> dict[tuple, float]:
    """Return {(season, measure, district, crop): value} from 2017 and 2018."""
    values: dict[tuple, float] = {}
    seen: set[tuple[str, str]] = set()
    sheets = {name.strip(): frame for name, frame in book.items()}
    for sheet in APPENDIX_SHEETS[year]:
        rows = sheets[sheet].values.tolist()
        for top, header in enumerate(rows):
            columns = {i: district_of(cell) for i, cell in enumerate(header) if district_of(cell)}
            if len(columns) < len(DISTRICTS):
                continue
            title = next(
                str(rows[i][0]) for i in range(top - 1, -1, -1)
                if re.search(r"yield|production|area", str(rows[i][0]), re.IGNORECASE)
            )
            # The block ends at its source line, e.g. "... Survey - Season B".
            end = next(i for i in range(top + 1, len(rows)) if "survey" in str(rows[i][0]).lower())
            season = re.search(r"season[\s_]+([ABC])\b", str(rows[end][0]), re.IGNORECASE)[1].upper()
            lowered = title.lower()
            if season == "C" or "cultivated" in lowered:
                continue  # 2017 gives cultivated area, which is not harvested area
            if "yield" in lowered:
                measure = "yield_kg_ha"
            elif "production" in lowered:
                measure = "production_t"
            else:
                measure = "harvested_ha"
            seen.add((season, measure))
            for row in rows[top + 1:end]:
                crop = CROPS.get(letters(row[0]))
                if crop is None:
                    continue
                for i, name in columns.items():
                    value = number(row[i])
                    if value is not None:
                        values[(season, measure, name, crop)] = value
    measures = MEASURES if year == 2018 else ("yield_kg_ha", "production_t")
    expected = {(season, measure) for season in "AB" for measure in measures}
    if seen != expected:
        raise ValueError(f"tables not found: {sorted(expected - seen)}")
    return values


def read_year(path: Path, year: int) -> list[dict]:
    book = pd.read_excel(path, sheet_name=None, header=None, engine="calamine")
    values = read_appendix(book, year) if year in APPENDIX_SHEETS else read_wide(book)
    rows = []
    for season, name, crop in sorted({(s, d, c) for s, _, d, c in values}):
        record = {measure: values.get((season, measure, name, crop)) for measure in MEASURES}
        if record["yield_kg_ha"] == 0:
            record["yield_kg_ha"] = None  # a zero yield means the crop was not grown
        if not any(record.values()):
            continue
        rows.append({
            "district": name,
            "season": season,
            "year": year - 1 if season == "A" else year,
            "sas_year": year,
            "crop": crop,
            **record,
        })
    return rows


def mismatches(rows: list[dict]) -> tuple[int, int]:
    """Count rows where yield differs from production / area by more than 5%."""
    checked = bad = 0
    for row in rows:
        yield_, area, production = (row[measure] for measure in MEASURES)
        # Small figures are rounded too coarsely in the tables to compare.
        if not yield_ or not area or not production or area < 50 or production < 50:
            continue
        checked += 1
        bad += abs(production / area * 1000 - yield_) > 0.05 * yield_
    return bad, checked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, nargs="+", default=sorted(WORKBOOKS), choices=sorted(WORKBOOKS))
    parser.add_argument("--workbooks", type=Path, default=DATA_DIR / "raw" / "sas",
                        help="folder for the downloaded Excel files")
    parser.add_argument("--out", type=Path, default=DATA_DIR / "processed" / "sas_district_yields.csv")
    args = parser.parse_args()

    rows: list[dict] = []
    for year in args.years:
        year_rows = read_year(download(year, args.workbooks), year)
        bad, checked = mismatches(year_rows)
        districts = len({row["district"] for row in year_rows})
        print(f"{year}: {len(year_rows)} rows, {districts} districts, "
              f"{bad} of {checked} yields disagree with production/area", file=sys.stderr)
        rows += year_rows

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["district", "season", "year", "sas_year", "crop", *MEASURES])
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 2) if isinstance(v, float) else v for k, v in row.items()})
    print(f"wrote {len(rows)} rows to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
