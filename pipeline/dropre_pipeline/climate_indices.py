"""El Niño (ONI) and Indian Ocean Dipole (DMI) monthly series.

Downloads NOAA's public text files, parses them into one long table
(`index_name`, `month`, `value`) and writes it as CSV to `paths.CLIMATE_INDICES_FILE`.

Month convention: `month` is the first day of the last calendar month whose data
went into the value. For ONI, a three-month running mean, that is the last month
of the window (`DJF 1950` -> 1950-02-01, `NDJ 1950` -> 1951-01-01), not CPC's
centre-month label. A value is therefore never available before its `month` ends.

Run from `pipeline/`:  python -m dropre_pipeline.climate_indices
"""

import os
import sys
import tempfile
import urllib.request
from pathlib import Path

import pandas as pd

from dropre_pipeline.paths import CLIMATE_INDICES_FILE

ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
DMI_URL = "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data"

ONI_NAME = "nino34_oni"
DMI_NAME = "iod_dmi"
COLUMNS = ["index_name", "month", "value"]

ONI_HEADER = ["SEAS", "YR", "TOTAL", "ANOM"]
# Season code -> (last month of the window, years to add to the row's YR).
ONI_SEASON_END: dict[str, tuple[int, int]] = {
    "DJF": (2, 0),
    "JFM": (3, 0),
    "FMA": (4, 0),
    "MAM": (5, 0),
    "AMJ": (6, 0),
    "MJJ": (7, 0),
    "JJA": (8, 0),
    "JAS": (9, 0),
    "ASO": (10, 0),
    "SON": (11, 0),
    "OND": (12, 0),
    "NDJ": (1, 1),
}


def _frame(name: str, rows: list[tuple[pd.Timestamp, float]]) -> pd.DataFrame:
    months = [month for month, _ in rows]
    values = [value for _, value in rows]
    return pd.DataFrame(
        {
            "index_name": pd.Series([name] * len(rows), dtype="str"),
            "month": pd.to_datetime(pd.Series(months, dtype="datetime64[ns]")),
            "value": pd.Series(values, dtype="float64"),
        },
        columns=COLUMNS,
    )


def parse_oni(text: str) -> pd.DataFrame:
    """Parse CPC's `oni.ascii.txt`, keeping the ANOM column as `value`."""
    lines = [(number, line.split()) for number, line in enumerate(text.splitlines(), 1)]
    lines = [(number, fields) for number, fields in lines if fields]
    if not lines or lines[0][1] != ONI_HEADER:
        raise ValueError(f"ONI: expected header {' '.join(ONI_HEADER)!r} on the first line")

    rows: list[tuple[pd.Timestamp, float]] = []
    for number, fields in lines[1:]:
        if len(fields) != 4:
            raise ValueError(f"ONI line {number}: expected 4 fields, got {' '.join(fields)!r}")
        season, year_text, _total, anom_text = fields
        if season not in ONI_SEASON_END:
            raise ValueError(f"ONI line {number}: unknown season code {season!r}")
        try:
            year = int(year_text)
            anom = float(anom_text)
        except ValueError:
            raise ValueError(f"ONI line {number}: bad number in {' '.join(fields)!r}") from None
        end_month, year_shift = ONI_SEASON_END[season]
        rows.append((pd.Timestamp(year + year_shift, end_month, 1), anom))
    return _frame(ONI_NAME, rows)


def parse_dmi(text: str) -> pd.DataFrame:
    """Parse NOAA PSL's `dmi.had.long.data` (year range, year rows, missing value, notes)."""
    lines = [line.split() for line in text.splitlines()]
    lines = [fields for fields in lines if fields]
    if not lines or len(lines[0]) != 2:
        raise ValueError("DMI: expected '<first_year> <last_year>' on the first line")
    try:
        first_year, last_year = int(lines[0][0]), int(lines[0][1])
    except ValueError:
        raise ValueError("DMI: first line must hold two years") from None
    n_years = last_year - first_year + 1
    if n_years < 1:
        raise ValueError(f"DMI: bad year range {first_year}-{last_year}")
    if len(lines) < n_years + 2:
        raise ValueError(f"DMI: expected {n_years} year rows and a missing-value line")

    missing_line = lines[n_years + 1]
    if len(missing_line) != 1:
        raise ValueError(f"DMI: expected a missing-value line after {last_year}")
    try:
        missing = float(missing_line[0])
    except ValueError:
        raise ValueError(f"DMI: bad missing-value line {missing_line[0]!r}") from None

    rows: list[tuple[pd.Timestamp, float]] = []
    for offset, fields in enumerate(lines[1 : n_years + 1]):
        year = first_year + offset
        if len(fields) != 13:
            raise ValueError(f"DMI {year}: expected year and 12 values, got {len(fields)} fields")
        try:
            row_year = int(fields[0])
            values = [float(value) for value in fields[1:]]
        except ValueError:
            raise ValueError(f"DMI {year}: bad number in row") from None
        if row_year != year:
            raise ValueError(f"DMI: expected a row for {year}, found {row_year}")
        for month, value in enumerate(values, 1):
            if value != missing:
                rows.append((pd.Timestamp(year, month, 1), value))
    return _frame(DMI_NAME, rows)


def combine(oni: pd.DataFrame, dmi: pd.DataFrame) -> pd.DataFrame:
    """One long table sorted by index then month; a repeated (index, month) is an error."""
    df = pd.concat([oni, dmi], ignore_index=True)
    duplicated = df.duplicated(["index_name", "month"], keep=False)
    if duplicated.any():
        first = df[duplicated].iloc[0]
        raise ValueError(f"duplicate {first['index_name']} value for {first['month']:%Y-%m}")
    return df.sort_values(["index_name", "month"], ignore_index=True)


def write_indices(df: pd.DataFrame, path: Path) -> None:
    """Write CSV (`month` as an ISO date), replacing `path` only once the new file is complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    os.close(fd)
    try:
        df.to_csv(tmp_name, index=False, date_format="%Y-%m-%d")
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def fetch_text(url: str, timeout: float = 30) -> str:
    """Download a text file. HTTP errors (non-2xx) and network failures raise OSError."""
    request = urllib.request.Request(url, headers={"User-Agent": "dropre-pipeline"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def main() -> int:
    sources = [(ONI_NAME, ONI_URL, parse_oni), (DMI_NAME, DMI_URL, parse_dmi)]
    frames: list[pd.DataFrame] = []
    for name, url, parse in sources:
        try:
            frames.append(parse(fetch_text(url)))
        except (OSError, ValueError, UnicodeDecodeError) as error:
            print(f"climate indices: {name} from {url} failed: {error}", file=sys.stderr)
            return 1

    df = combine(*frames)
    write_indices(df, CLIMATE_INDICES_FILE)
    print(f"Wrote {len(df)} rows to {CLIMATE_INDICES_FILE}")
    for name, group in df.groupby("index_name"):
        print(f"  {name}: {len(group)} months, {group['month'].min():%Y-%m} to {group['month'].max():%Y-%m}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
