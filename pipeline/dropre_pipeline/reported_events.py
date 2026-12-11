"""Reported drought events and the `check_status` they give the season labels."""

from pathlib import Path

import numpy as np
import pandas as pd

PROVINCES: dict[str, tuple[str, ...]] = {
    "Eastern": ("Bugesera", "Gatsibo", "Kayonza", "Kirehe", "Ngoma", "Nyagatare", "Rwamagana"),
    "Northern": ("Burera", "Gakenke", "Gicumbi", "Musanze", "Rulindo"),
    "Southern": ("Gisagara", "Huye", "Kamonyi", "Muhanga", "Nyamagabe", "Nyanza", "Nyaruguru", "Ruhango"),
    "Western": ("Karongi", "Ngororero", "Nyabihu", "Nyamasheke", "Rubavu", "Rusizi", "Rutsiro"),
    "Kigali City": ("Gasabo", "Kicukiro", "Nyarugenge"),
}
DISTRICTS = frozenset(name for names in PROVINCES.values() for name in names)
COLUMNS = ["district", "province", "season", "year", "source", "description", "url"]
LABEL_KEY = ["district", "season", "year"]


def _problem(row: pd.Series) -> str | None:
    if bool(row["district"]) == bool(row["province"]):
        return "fill exactly one of district or province"
    if row["district"] and row["district"] not in DISTRICTS:
        return f"unknown district {row['district']!r}"
    if row["province"] and row["province"] not in PROVINCES:
        return f"unknown province {row['province']!r}"
    if row["season"] not in ("A", "B"):
        return f"season must be A or B, not {row['season']!r}"
    if not row["year"].isdigit():
        return "year is missing or not a whole number"
    if not row["source"] or not row["url"]:
        return "source and url are required"
    return None


def load_events(path: Path) -> pd.DataFrame:
    """Read and validate the events CSV. Empty cells are empty strings."""
    events = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in COLUMNS if column not in events.columns]
    if missing:
        raise ValueError(f"events file is missing columns: {', '.join(missing)}")
    events = events[COLUMNS].apply(lambda column: column.str.strip())
    for index, row in events.iterrows():
        problem = _problem(row)
        if problem:
            raise ValueError(f"events file line {int(index) + 2}: {problem}")
    return events.astype({"year": int})


def apply_check_status(labels: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Set `check_status` from district reports; province-only rows never set it."""
    reports = events.loc[events["district"] != "", LABEL_KEY]
    reported = pd.MultiIndex.from_frame(labels[LABEL_KEY]).isin(pd.MultiIndex.from_frame(reports))
    flag = labels["drought_moderate_or_worse"].astype("boolean")
    status = np.where(flag.fillna(False).to_numpy(dtype=bool), "matches_report", "conflicts")
    out = labels.copy()
    out["check_status"] = np.where(reported & flag.notna().to_numpy(), status, "unchecked")
    return out
