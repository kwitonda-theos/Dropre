from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dropre_pipeline import label_checks as lc

YEARS = [2017, 2018, 2019, 2020, 2021]


def yields_table(values: list[float | None], crop: str = "maize") -> pd.DataFrame:
    return pd.DataFrame(
        {"district": "Kayonza", "season": "B", "year": YEARS[: len(values)], "crop": crop, "yield_kg_ha": values}
    )


def labels_table(drought_years: tuple[int, ...] = (2017,)) -> pd.DataFrame:
    flags = [year in drought_years for year in YEARS]
    return pd.DataFrame(
        {
            "district": "Kayonza",
            "season": "B",
            "year": YEARS,
            "spi": [-1.2, -0.5, 0.0, 0.5, 1.0],
            "spei": [-1.1, -0.4, 0.1, 0.6, 1.1],
            "drought_moderate_or_worse": flags,
            "drought_severe_or_worse": False,
            "check_status": "unchecked",
        }
    )


def test_anomaly_is_relative_to_the_median() -> None:
    result, short = lc.yield_anomalies(yields_table([85, 90, 100, 110, 130]))
    assert short == 0
    assert list(result["median_yield_kg_ha"]) == [100] * 5
    assert list(result["anomaly"]) == pytest.approx([-0.15, -0.10, 0.0, 0.10, 0.30])


def test_short_groups_empty_yields_and_other_crops_are_left_out() -> None:
    yields = pd.concat([
        yields_table([85, 90, 100, 110, None]),
        yields_table([1, 2, 3, 4, 5], crop="bush_beans"),
        yields_table([1, 2, 3, 4, 5], crop="cassava"),
    ])
    result, short = lc.yield_anomalies(yields)
    assert short == 1
    assert set(result["crop"]) == {"bush_beans"} and len(result) == 5


def test_summary_counts_a_shortfall_at_exactly_15_percent() -> None:
    anomalies, _ = lc.yield_anomalies(yields_table([85, 90, 100, 110, 130]))
    row = lc.summarize(lc.compare(anomalies, labels_table())).iloc[0]
    assert (row["compared"], row["drought_n"]) == (5, 1)
    assert row["drought_median_anomaly"] == pytest.approx(-0.15)
    assert row["other_median_anomaly"] == pytest.approx(0.05)
    assert row["drought_shortfall_share"] == 1.0 and row["other_shortfall_share"] == 0.0
    assert row["spearman_spi"] == pytest.approx(1.0)


def test_season_without_drought_has_no_value() -> None:
    anomalies, _ = lc.yield_anomalies(yields_table([85, 90, 100, 110, 130]))
    table = lc.compare(anomalies, labels_table(drought_years=()))
    row = lc.summarize(table).iloc[0]
    assert row["drought_n"] == 0
    assert np.isnan(row["drought_median_anomaly"]) and np.isnan(row["drought_shortfall_share"])
    assert lc.drought_districts_by_year(table)["B"].sum() == 0


def point_main_at(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name, file in (("EVENTS_FILE", "events.csv"), ("LABELS_OUT", "labels.csv"),
                       ("YIELDS_FILE", "yields.csv"), ("YIELD_CHECK_OUT", "check.csv")):
        monkeypatch.setattr(lc, name, tmp_path / file)


def test_main_updates_status_and_writes_yield_table(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    labels_table().to_csv(tmp_path / "labels.csv", index=False)
    yields_table([85, 90, 100, 110, 130]).to_csv(tmp_path / "yields.csv", index=False)
    (tmp_path / "events.csv").write_text(
        "district,province,season,year,source,description,url\n"
        "Kayonza,,B,2017,s,d,u\n,Eastern,B,2017,s,d,u\n",
        encoding="utf-8",
    )
    point_main_at(monkeypatch, tmp_path)

    assert lc.main() == 0
    labels = pd.read_csv(tmp_path / "labels.csv")
    assert list(labels["check_status"]) == ["matches_report"] + ["unchecked"] * 4
    assert list(pd.read_csv(tmp_path / "check.csv").columns) == lc.OUTPUT_COLUMNS
    assert "Province report Eastern B 2017: 1 of 1" in capsys.readouterr().out


def test_main_writes_nothing_without_yields(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    labels_table().to_csv(tmp_path / "labels.csv", index=False)
    before = (tmp_path / "labels.csv").read_bytes()
    (tmp_path / "events.csv").write_text(
        "district,province,season,year,source,description,url\nKayonza,,B,2017,s,d,u\n", encoding="utf-8"
    )
    point_main_at(monkeypatch, tmp_path)

    assert lc.main() == 1
    assert "label checks: failed" in capsys.readouterr().err
    assert (tmp_path / "labels.csv").read_bytes() == before
    assert not (tmp_path / "check.csv").exists()
