"""Check the season drought labels against drought reports and crop yields.

Sets `check_status` in the labels file from the reported events, and compares
maize and bush bean yields with each district's own median.

Run from `pipeline/`:  python -m dropre_pipeline.label_checks
"""

import sys

import pandas as pd

from dropre_pipeline.drought_labels import LABELS_OUT, _write_csv
from dropre_pipeline.paths import EVENTS_FILE, PROCESSED_DIR
from dropre_pipeline.reported_events import LABEL_KEY, PROVINCES, apply_check_status, load_events

YIELDS_FILE = PROCESSED_DIR / "sas_district_yields.csv"
YIELD_CHECK_OUT = PROCESSED_DIR / "label_check_yields.csv"

CROPS = ("maize", "bush_beans")
MIN_YEARS = 5
SHORTFALL = -0.15
FLAG = "drought_moderate_or_worse"
OUTPUT_COLUMNS = [
    *LABEL_KEY, "crop", "yield_kg_ha", "median_yield_kg_ha", "anomaly",
    "spi", "spei", FLAG, "drought_severe_or_worse",
]


def yield_anomalies(yields: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """`yield / median - 1` per district, season and crop.

    Returns the rows and the number of groups left out for having too few years.
    """
    rows = yields[yields["crop"].isin(CROPS) & yields["yield_kg_ha"].notna()]
    groups = rows.groupby(["district", "season", "crop"])["yield_kg_ha"]
    count = groups.transform("size")
    out = rows[[*LABEL_KEY, "crop", "yield_kg_ha"]].copy()
    out["median_yield_kg_ha"] = groups.transform("median")
    # Rounded so a yield exactly 15% below the median is not lost to float error.
    out["anomaly"] = (out["yield_kg_ha"] / out["median_yield_kg_ha"] - 1).round(6)
    short = rows.loc[count < MIN_YEARS, ["district", "season", "crop"]].drop_duplicates()
    return out[count >= MIN_YEARS].reset_index(drop=True), len(short)


def compare(anomalies: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Join yield anomalies to the labels for the same district, season and year."""
    columns = [*LABEL_KEY, "spi", "spei", FLAG, "drought_severe_or_worse"]
    joined = anomalies.merge(labels[columns], on=LABEL_KEY, how="inner", validate="many_to_one")
    return joined[OUTPUT_COLUMNS].sort_values([*LABEL_KEY, "crop"], ignore_index=True)


def summarize(table: pd.DataFrame) -> pd.DataFrame:
    """Per crop and season: anomalies under drought and other labels, and correlations."""
    rows = []
    for (crop, season), group in table.groupby(["crop", "season"]):
        flag = group[FLAG].astype("boolean")
        drought = group.loc[flag.fillna(False).to_numpy(dtype=bool), "anomaly"]
        other = group.loc[(~flag).fillna(False).to_numpy(dtype=bool), "anomaly"]
        rows.append({
            "crop": crop,
            "season": season,
            "compared": len(group),
            "drought_n": len(drought),
            "drought_median_anomaly": drought.median(),
            "other_median_anomaly": other.median(),
            "drought_shortfall_share": (drought <= SHORTFALL).mean(),
            "other_shortfall_share": (other <= SHORTFALL).mean(),
            "spearman_spi": group["spi"].corr(group["anomaly"], method="spearman"),
            "spearman_spei": group["spei"].corr(group["anomaly"], method="spearman"),
        })
    return pd.DataFrame(rows)


def drought_districts_by_year(table: pd.DataFrame) -> pd.DataFrame:
    """Number of compared districts labelled drought, by year and season."""
    seasons = table.drop_duplicates(LABEL_KEY)
    flags = seasons[FLAG].astype("boolean").fillna(False).astype(int)
    return flags.groupby([seasons["year"], seasons["season"]]).sum().unstack()


def _print_reports(labels: pd.DataFrame, events: pd.DataFrame) -> None:
    counts = labels["check_status"].value_counts()
    print("check_status: " + ", ".join(f"{name} {count}" for name, count in counts.items()))
    checked = labels[labels["check_status"] != "unchecked"].sort_values(["year", "season", "district"])
    print(checked[[*LABEL_KEY, "spi", "spei", "check_status"]].to_string(index=False))

    reports = events.loc[events["district"] != "", LABEL_KEY].drop_duplicates()
    if len(reports) > len(checked):
        print(f"WARNING: {len(reports) - len(checked)} reported district-seasons have no label")

    for event in events[events["province"] != ""].itertuples():
        rows = labels[
            labels["district"].isin(PROVINCES[event.province])
            & (labels["season"] == event.season)
            & (labels["year"] == event.year)
        ]
        flagged = int(rows[FLAG].astype("boolean").sum())
        print(f"Province report {event.province} {event.season} {event.year}: "
              f"{flagged} of {len(rows)} districts labelled drought")


def main() -> int:
    try:
        events = load_events(EVENTS_FILE)
        labels = apply_check_status(pd.read_csv(LABELS_OUT), events)
        anomalies, short = yield_anomalies(pd.read_csv(YIELDS_FILE))
        table = compare(anomalies, labels)
    except (OSError, ValueError, KeyError) as error:
        print(f"label checks: failed: {error}", file=sys.stderr)
        return 1

    _write_csv(labels, LABELS_OUT)
    _write_csv(table, YIELD_CHECK_OUT)

    _print_reports(labels, events)
    print(f"\nYield comparison ({short} groups left out with under {MIN_YEARS} years)")
    print(summarize(table).to_string(index=False, float_format="%.3f", na_rep="-"))
    print("\nDistricts labelled drought, among those with yields")
    print(drought_districts_by_year(table).to_string(na_rep="-"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
