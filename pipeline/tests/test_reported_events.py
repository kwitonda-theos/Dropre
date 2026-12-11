from pathlib import Path

import pandas as pd
import pytest

from dropre_pipeline import reported_events as re_

HEADER = "district,province,season,year,source,description,url\n"


def write_events(path: Path, *rows: str) -> Path:
    path.write_text(HEADER + "".join(f"{row}\n" for row in rows), encoding="utf-8")
    return path


def labels_table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "district": ["Kayonza", "Kirehe", "Ngoma", "Bugesera"],
            "season": ["B"] * 4,
            "year": [2016] * 4,
            "drought_moderate_or_worse": pd.array([True, False, True, pd.NA], dtype="boolean"),
            "check_status": ["unchecked"] * 4,
        }
    )


def test_provinces_cover_30_districts_once() -> None:
    assert sum(len(names) for names in re_.PROVINCES.values()) == len(re_.DISTRICTS) == 30


def test_status_match_conflict_no_report_and_empty_flag(tmp_path: Path) -> None:
    events = re_.load_events(write_events(
        tmp_path / "e.csv",
        "Kayonza,,B,2016,s,d,u",
        "Kayonza,,B,2016,s2,d,u2",
        "Kirehe,,B,2016,s,d,u",
        "Bugesera,,B,2016,s,d,u",
    ))
    result = re_.apply_check_status(labels_table(), events)
    assert list(result["check_status"]) == ["matches_report", "conflicts", "unchecked", "unchecked"]
    assert len(result) == 4


def test_province_row_sets_no_status(tmp_path: Path) -> None:
    events = re_.load_events(write_events(tmp_path / "e.csv", ",Eastern,B,2016,s,d,u"))
    assert set(re_.apply_check_status(labels_table(), events)["check_status"]) == {"unchecked"}


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("Kayonzo,,B,2016,s,d,u", "unknown district"),
        (",East,B,2016,s,d,u", "unknown province"),
        ("Kayonza,Eastern,B,2016,s,d,u", "exactly one"),
        (",,B,2016,s,d,u", "exactly one"),
        ("Kayonza,,C,2016,s,d,u", "season"),
        ("Kayonza,,B,,s,d,u", "year"),
        ("Kayonza,,B,2016,,d,u", "source and url"),
        ("Kayonza,,B,2016,s,d,", "source and url"),
    ],
)
def test_invalid_rows_name_the_line(tmp_path: Path, row: str, message: str) -> None:
    path = write_events(tmp_path / "e.csv", "Ngoma,,A,2021,s,d,u", row)
    with pytest.raises(ValueError, match=f"line 3: .*{message}"):
        re_.load_events(path)


def test_missing_column_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "e.csv").write_text("district,season\nKayonza,B\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing columns"):
        re_.load_events(tmp_path / "e.csv")
