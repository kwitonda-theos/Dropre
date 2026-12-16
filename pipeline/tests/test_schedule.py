from datetime import date

import pytest

from dropre_pipeline import schedule


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2027, 8, 31), ("A", 2027)),
        (date(2027, 2, 28), ("B", 2027)),
        (date(2028, 2, 28), None),  # leap year: Season B is issued on the 29th
        (date(2028, 2, 29), ("B", 2028)),
        (date(2027, 8, 30), None),
        (date(2027, 3, 1), None),
    ],
)
def test_season_due(day, expected):
    assert schedule.season_due(day) == expected


def test_main_prints_github_output_lines(capsys):
    assert schedule.main(["--date", "2027-08-31"]) == 0
    assert capsys.readouterr().out == "season=A\nyear=2027\n"


def test_main_defaults_to_utc_today(monkeypatch, capsys):
    monkeypatch.setattr(schedule, "utc_today", lambda: date(2028, 2, 29))
    assert schedule.main([]) == 0
    assert capsys.readouterr().out == "season=B\nyear=2028\n"


def test_main_prints_nothing_when_not_due(capsys):
    assert schedule.main(["--date", "2027-06-15"]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "2027-06-15" in captured.err


def test_main_rejects_bad_date():
    with pytest.raises(SystemExit) as exit_info:
        schedule.main(["--date", "31-08-2027"])
    assert exit_info.value.code == 2
