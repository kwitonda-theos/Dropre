from pathlib import Path

import pandas as pd
import pytest

from dropre_pipeline import climate_indices as ci

ONI_TEXT = """\
 SEAS  YR   TOTAL   ANOM
  DJF 1950  24.72  -1.53
  JFM 1950  25.17  -1.34
  NDJ 1950  25.02  -0.83
"""

DMI_TEXT = """\
 2000 2001
 2000 0.1 0.2 0.3 0.4 0.5 0.6 0.7 0.8 0.9 1.0 1.1 1.2
 2001 -0.1 -0.2 -0.3 -0.4 -0.5 -0.6 -0.7 -0.8 -0.9 -1.0 -1.1 -9999.000
 -9999
 DMI HadISST1.1
 Dipole Mode Index, see https://psl.noaa.gov
"""


def month(text: str) -> pd.Timestamp:
    return pd.Timestamp(text + "-01")


def test_parse_oni_keeps_anomaly_and_end_month() -> None:
    df = ci.parse_oni(ONI_TEXT)
    assert list(df.columns) == ci.COLUMNS
    assert (df["index_name"] == "nino34_oni").all()
    assert list(df["month"]) == [month("1950-02"), month("1950-03"), month("1951-01")]
    assert list(df["value"]) == [-1.53, -1.34, -0.83]


@pytest.mark.parametrize(
    "text",
    [
        "SEAS YR ANOM\nDJF 1950 -1.53\n",
        " SEAS  YR   TOTAL   ANOM\n XYZ 1950 24.72 -1.53\n",
        " SEAS  YR   TOTAL   ANOM\n DJF 1950 -1.53\n",
        " SEAS  YR   TOTAL   ANOM\n DJF 1950 24.72 n/a\n",
    ],
    ids=["missing-header", "unknown-season", "short-row", "bad-number"],
)
def test_parse_oni_rejects_malformed_text(text: str) -> None:
    with pytest.raises(ValueError, match="ONI"):
        ci.parse_oni(text)


def test_parse_oni_error_names_the_line() -> None:
    with pytest.raises(ValueError, match="line 3"):
        ci.parse_oni(" SEAS  YR   TOTAL   ANOM\n DJF 1950 24.72 -1.53\n JFM 1950 -1.34\n")


def test_parse_dmi_drops_missing_and_ignores_trailer() -> None:
    df = ci.parse_dmi(DMI_TEXT)
    assert len(df) == 23
    assert (df["index_name"] == "iod_dmi").all()
    assert df["month"].iloc[0] == month("2000-01")
    assert df["month"].iloc[-1] == month("2001-11")
    assert df["value"].iloc[-1] == -1.1
    assert (df["value"] != -9999).all()


@pytest.mark.parametrize(
    "text",
    [
        " 2000 2001\n 2000 " + "0.1 " * 11 + "\n 2001 " + "0.1 " * 12 + "\n -9999\n",
        " 2000 2001\n 2000 " + "0.1 " * 12 + "\n -9999\n",
        " 2000 2001\n 2000 " + "0.1 " * 12 + "\n 2002 " + "0.1 " * 12 + "\n -9999\n",
        "DMI data\n",
    ],
    ids=["short-year-row", "missing-year-row", "wrong-year", "no-year-range"],
)
def test_parse_dmi_rejects_malformed_text(text: str) -> None:
    with pytest.raises(ValueError, match="DMI"):
        ci.parse_dmi(text)


def test_combine_sorts_by_index_then_month() -> None:
    df = ci.combine(ci.parse_oni(ONI_TEXT).iloc[::-1], ci.parse_dmi(DMI_TEXT))
    assert list(df["index_name"].unique()) == ["iod_dmi", "nino34_oni"]
    assert df.groupby("index_name")["month"].apply(lambda m: m.is_monotonic_increasing).all()
    assert list(df.index) == list(range(len(df)))


def test_combine_rejects_duplicate_month() -> None:
    oni = ci.parse_oni(ONI_TEXT)
    with pytest.raises(ValueError, match="duplicate nino34_oni value for 1950-02"):
        ci.combine(pd.concat([oni, oni.iloc[:1]]), ci.parse_dmi(DMI_TEXT))


def test_write_indices_round_trips_csv(tmp_path: Path) -> None:
    df = ci.combine(ci.parse_oni(ONI_TEXT), ci.parse_dmi(DMI_TEXT))
    path = tmp_path / "nested" / "climate_indices.csv"
    ci.write_indices(df, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "index_name,month,value"
    assert "nino34_oni,1950-02-01,-1.53" in lines
    back = pd.read_csv(path, parse_dates=["month"])
    pd.testing.assert_frame_equal(back, df, check_dtype=False)
    assert back["month"].dtype.kind == "M"
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_write_indices_keeps_old_file_when_write_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(self: pd.DataFrame, *args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    path = tmp_path / "climate_indices.csv"
    path.write_bytes(b"old")
    monkeypatch.setattr(pd.DataFrame, "to_csv", fail)
    with pytest.raises(OSError, match="disk full"):
        ci.write_indices(ci.parse_oni(ONI_TEXT), path)
    assert path.read_bytes() == b"old"
    assert [p.name for p in tmp_path.iterdir()] == [path.name]


def test_main_reports_failed_download(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    def fail(url: str, timeout: float = 30) -> str:
        raise OSError("network down")

    out = tmp_path / "climate_indices.csv"
    monkeypatch.setattr(ci, "fetch_text", fail)
    monkeypatch.setattr(ci, "CLIMATE_INDICES_FILE", out)
    assert ci.main() == 1
    assert "nino34_oni" in capsys.readouterr().err
    assert not out.exists()


def test_main_writes_both_indices(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    texts = {ci.ONI_URL: ONI_TEXT, ci.DMI_URL: DMI_TEXT}
    out = tmp_path / "climate_indices.csv"
    monkeypatch.setattr(ci, "fetch_text", lambda url, timeout=30: texts[url])
    monkeypatch.setattr(ci, "CLIMATE_INDICES_FILE", out)
    assert ci.main() == 0
    assert sorted(pd.read_csv(out)["index_name"].unique()) == ["iod_dmi", "nino34_oni"]
