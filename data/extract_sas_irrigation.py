#!/usr/bin/env python3
"""Build a district irrigation table from NISR's Seasonal Agricultural Survey.

Reads the "Percentage of farmers who practiced agricultural practices" tables
for Seasons A and B and keeps the Overall column under "Farmers who practiced
irrigation (%)". This is the share of farmers who irrigated, not the share of
land irrigated. Only the 2025 survey is read; the tables are found by title, so
another year can be added to YEARS once its layout has been checked.

Needs: pandas, python-calamine  (pip install pandas python-calamine)

Example
    python data/extract_sas_irrigation.py

Output columns: district, season, sas_year, irrigating_farmers_pct
"""
import argparse
import csv
import re
import sys
from pathlib import Path

import pandas as pd

from extract_sas_yields import DATA_DIR, DISTRICTS, district_of, download, number

YEARS = (2025,)
TITLE = re.compile(r"season\s*(?P<season>[AB])\s*_\s*percentage of farmers who practiced agricultural practices",
                   re.IGNORECASE)
COLUMN = "farmers who practiced irrigation"


def read_table(rows: list[list]) -> dict[str, float]:
    """Return {district: Overall irrigation %} from one table's rows."""
    header = next((row for row in rows if any(COLUMN in str(cell).lower() for cell in row)), None)
    if header is None:
        raise ValueError(f"no {COLUMN!r} column")
    column = next(i for i, cell in enumerate(header) if COLUMN in str(cell).lower())
    side = header.index(next(cell for cell in header if str(cell).strip().lower() == "district"))
    values: dict[str, float] = {}
    for row in rows:
        name = district_of(row[side])
        if name is None:
            continue
        if name in values:
            raise ValueError(f"{name} appears twice")
        value = number(row[column])
        if value is None or not 0 <= value <= 100:
            raise ValueError(f"{name}: irrigation value {row[column]!r} is not a percentage")
        values[name] = value
    missing = sorted(set(DISTRICTS) - set(values))
    if missing:
        raise ValueError(f"districts missing: {', '.join(missing)}")
    return values


def read_year(path: Path, year: int) -> list[dict]:
    book = pd.read_excel(path, sheet_name=None, header=None, engine="calamine")
    found: dict[str, dict[str, float]] = {}
    for sheet, frame in book.items():
        rows = frame.values.tolist()
        top = " ".join(str(cell) for row in rows[:4] for cell in row if isinstance(cell, str))
        match = TITLE.search(top)
        if not match:
            continue
        season = match["season"].upper()
        if season in found:
            raise ValueError(f"{year}: two sheets hold Season {season}; second is {sheet!r}")
        try:
            found[season] = read_table(rows)
        except ValueError as error:
            raise ValueError(f"{year} sheet {sheet!r}: {error}") from None
    missing = sorted(set("AB") - set(found))
    if missing:
        raise ValueError(f"{year}: irrigation tables not found for Season {', '.join(missing)}")
    return [
        {"district": name, "season": season, "sas_year": year, "irrigating_farmers_pct": found[season][name]}
        for season in "AB" for name in DISTRICTS
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workbooks", type=Path, default=DATA_DIR / "raw" / "sas",
                        help="folder for the downloaded Excel files")
    parser.add_argument("--out", type=Path, default=DATA_DIR / "processed" / "sas_district_irrigation.csv")
    args = parser.parse_args()

    rows: list[dict] = []
    for year in YEARS:
        rows += read_year(download(year, args.workbooks), year)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["district", "season", "sas_year", "irrigating_farmers_pct"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
