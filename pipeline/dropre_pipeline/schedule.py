"""Say which season's forecast is due on a date, for the scheduled job.

A forecast is due on its issue date (`features.issue_date`): 31 August for
Season A and the last day of February for Season B, of the year of the rains.
When due, prints `season=<A|B>` and `year=<YYYY>` on two lines, the format of
`$GITHUB_OUTPUT`; otherwise prints nothing to stdout. Exits 0 either way.

Run from `pipeline/`:  python -m dropre_pipeline.schedule [--date YYYY-MM-DD]
"""

import argparse
import sys
from datetime import date, datetime, timezone

from dropre_pipeline.features import issue_date


def season_due(day: date) -> tuple[str, int] | None:
    """(season, year) whose forecast is issued on `day`, or None."""
    for season in ("A", "B"):
        if issue_date(season, day.year).date() == day:
            return season, day.year
    return None


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m dropre_pipeline.schedule", description=__doc__.splitlines()[0])
    parser.add_argument("--date", type=date.fromisoformat, help="YYYY-MM-DD; default today in UTC")
    args = parser.parse_args(argv)
    day = args.date or utc_today()
    due = season_due(day)
    if due is None:
        print(f"schedule: no forecast is issued on {day:%Y-%m-%d}", file=sys.stderr)
        return 0
    season, year = due
    print(f"season={season}")
    print(f"year={year}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
