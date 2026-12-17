import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score

from dropre_pipeline import baselines as bl
from dropre_pipeline import evaluation as ev
from dropre_pipeline import features as ft

MODERATE = bl.TARGETS["moderate"]
SEVERE = bl.TARGETS["severe"]


# ---------- splits ----------


def test_year_blocks_of_five() -> None:
    blocks = ev.year_blocks(range(1981, 2026))
    assert len(blocks) == 9
    assert blocks[0] == [1981, 1982, 1983, 1984, 1985]
    assert blocks[-1] == [2021, 2022, 2023, 2024, 2025]
    assert ev.year_blocks(range(2000, 2007)) == [[2000, 2001, 2002, 2003, 2004], [2005, 2006]]


def test_labelled_years_skip_years_without_labels() -> None:
    labels = pd.DataFrame(
        {
            "district": ["X", "X", "X"],
            "season": ["A", "A", "A"],
            "year": [1990, 1991, 1992],
            MODERATE: pd.array([True, pd.NA, False], dtype="boolean"),
            SEVERE: pd.array([False, pd.NA, pd.NA], dtype="boolean"),
        }
    )
    assert ev.labelled_years(labels) == [1990, 1992]


def climate_table(districts: list[str], years: range, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = [(d, y, m) for d in districts for y in years for m in range(1, 13)]
    df = pd.DataFrame(rows, columns=["district", "year", "month"])
    df["rain_mm"] = rng.gamma(2.0, 50.0, size=len(df))
    df["pet_mm"] = rng.normal(80.0, 5.0, size=len(df))
    df["soil_m3_l2"] = rng.normal(0.35, 0.03, size=len(df))
    return df


def index_table(first: int, last: int, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    months = pd.date_range(f"{first}-01-01", f"{last}-12-01", freq="MS")
    frames = [
        pd.DataFrame({"index_name": name, "month": months, "value": rng.normal(0, 1, size=len(months))})
        for name in (ft.ONI, ft.DMI)
    ]
    return pd.concat(frames, ignore_index=True)


def test_cross_validate_predicts_each_block_from_the_other_years(monkeypatch) -> None:
    districts = ["Bugesera", "Kayonza"]
    climate = climate_table(districts, range(1990, 2006))
    indices = index_table(1989, 2006)
    years = range(1991, 2006)
    rng = np.random.default_rng(3)
    labels = pd.DataFrame([(d, s, y) for d in districts for s in ("A", "B") for y in years], columns=bl.KEYS)
    labels[MODERATE] = pd.array(rng.random(len(labels)) < 0.4, dtype="boolean")
    labels[SEVERE] = pd.array(rng.random(len(labels)) < 0.3, dtype="boolean")
    folds = ev.year_blocks(years)
    assert len(folds) == 3

    calls: list[set[int]] = []
    passed: list = []
    real_build = ev.build_features

    def recording_build(climate, indices, reference_years, satellite_soil=None, seasonal=None):
        calls.append(set(reference_years))
        passed.append((satellite_soil, seasonal))
        return real_build(climate, indices, reference_years)  # the markers below are not real tables

    monkeypatch.setattr(ev, "build_features", recording_build)
    soil, seasonal = object(), object()
    out = ev.cross_validate(
        climate, indices, labels, bl.predict_baselines, folds, satellite_soil=soil, seasonal=seasonal
    )

    assert calls == [set(years) - set(fold) for fold in folds]
    assert all(s is soil and f is seasonal for s, f in passed)
    assert list(out.columns) == ev.PREDICTION_COLUMNS
    assert len(out) == len(labels) * len(bl.TARGETS) * len(bl.BASELINES)
    assert not out.duplicated(bl.KEYS + ["target", "model"]).any()

    fold = folds[1]
    train_years = set(years) - set(fold)
    table = bl.model_table(real_build(climate, indices, train_years), labels)
    expected = bl.predict_baselines(table, train_years, set(fold))
    key = bl.KEYS + ["target", "model"]
    got = out[out["year"].isin(fold)].sort_values(key, ignore_index=True)
    pd.testing.assert_frame_equal(got, expected.sort_values(key, ignore_index=True))


def test_cross_validate_rejects_overlapping_folds(monkeypatch) -> None:
    labels = pd.DataFrame(
        {"district": ["X"], "season": ["A"], "year": [2000], MODERATE: pd.array([True], dtype="boolean"),
         SEVERE: pd.array([False], dtype="boolean")}
    )
    monkeypatch.setattr(ev, "build_features", lambda *a, **k: None)
    monkeypatch.setattr(ev, "model_table", lambda *a: None)

    def predict(table, train_years, test_years):
        return pd.DataFrame(
            [("X", "A", 2000, "moderate", "m", 0.5, 1)], columns=ev.PREDICTION_COLUMNS
        )

    with pytest.raises(ValueError, match="overlap"):
        ev.cross_validate(None, None, labels, predict, [[2000], [2000]])


# ---------- scores ----------


def predictions(rows: list[tuple]) -> pd.DataFrame:
    """rows: (district, year, model, probability, observed), all Season A, moderate."""
    return pd.DataFrame(
        [(d, "A", y, "moderate", m, p, o) for d, y, m, p, o in rows], columns=ev.PREDICTION_COLUMNS
    )


def find(results: list[dict], **where) -> dict:
    matches = [r for r in results if all(r[k] == v for k, v in where.items())]
    assert len(matches) == 1, matches
    return matches[0]


def test_brier_and_skill_score() -> None:
    table = predictions(
        [
            ("X", 2000, "historical_rate", 0.5, 1),
            ("X", 2001, "historical_rate", 0.5, 0),
            ("X", 2000, "persistence", 0.8, 1),
            ("X", 2001, "persistence", 0.4, 0),
        ]
    )
    results = ev.score(table)
    ref = find(results, model_version="historical_rate", scope="overall")
    model = find(results, model_version="persistence", scope="overall")
    assert ref["brier"] == 0.25
    assert ref["brier_skill_score"] == 0.0
    assert model["brier"] == pytest.approx((0.04 + 0.16) / 2)
    assert model["brier_skill_score"] == pytest.approx(1 - 0.1 / 0.25)
    assert model["n"] == 2 and model["n_events"] == 1 and model["base_rate"] == 0.5
    assert model["baseline"] == "historical_rate"
    assert model["test_years"] == [2000, 2001]
    # Tiers vs the historical rate 0.5: 0.8 is 1.6x (Watch, no call), 0.4 is Normal.
    assert (model["hits"], model["misses"], model["false_alarms"], model["correct_negatives"]) == (0, 1, 0, 1)


def test_skill_score_is_null_when_reference_is_perfect() -> None:
    # Y gives the season a non-zero rate, so X's zero rate still has a tier reference.
    table = predictions(
        [
            ("X", 2000, "historical_rate", 0.0, 0),
            ("Y", 2000, "historical_rate", 1.0, 1),
            ("X", 2000, "logistic", 0.2, 0),
            ("Y", 2000, "logistic", 1.0, 1),
        ]
    )
    assert find(ev.score(table), model_version="logistic", scope="overall")["brier_skill_score"] is None


def test_perfect_forecast() -> None:
    table = predictions(
        [
            ("X", 2000, "historical_rate", 0.5, 1),
            ("X", 2001, "historical_rate", 0.5, 0),
            ("X", 2000, "logistic", 1.0, 1),
            ("X", 2001, "logistic", 0.0, 0),
        ]
    )
    result = find(ev.score(table), model_version="logistic", scope="overall")
    assert result["brier_skill_score"] == 1.0
    assert result["average_precision"] == 1.0


def test_district_and_decade_scopes() -> None:
    rows = []
    for district, years in (("X", (1981, 1989)), ("Y", (1990, 2001))):
        for year in years:
            rows.append((district, year, "historical_rate", 0.3, int(year == 1981)))
    results = ev.score(predictions(rows))
    district = find(results, scope="district", district="X")
    assert district["test_years"] == [1981, 1989] and district["decade"] is None
    assert district["reliability_bins"] is None and district["pr_curve"] is None
    assert district["average_precision"] is None
    assert find(results, scope="decade", decade=1980)["test_years"] == [1981, 1989]
    assert find(results, scope="decade", decade=1990)["test_years"] == [1990]
    assert find(results, scope="decade", decade=2000)["test_years"] == [2001]
    assert [r["scope"] for r in results].count("overall") == 1


def test_score_needs_a_reference_prediction() -> None:
    with pytest.raises(ValueError, match="historical_rate"):
        ev.score(predictions([("X", 2000, "logistic", 0.2, 0)]))


def test_reliability_bin_edges_and_empty_bins() -> None:
    probability = np.array([0.0, 0.05, 0.1, 0.3, 1.0, 0.95])
    observed = np.array([0, 0, 1, 0, 1, 1])
    bins = ev.reliability_bins(probability, observed)
    assert [(b["bin_low"], b["count"]) for b in bins] == [(0.0, 2), (0.1, 1), (0.3, 1), (0.9, 2)]
    assert bins[0]["mean_forecast"] == 0.025 and bins[0]["observed_frequency"] == 0.0
    assert bins[-1]["bin_high"] == 1.0 and bins[-1]["observed_frequency"] == 1.0


def test_precision_recall_curve() -> None:
    rng = np.random.default_rng(0)
    observed = (rng.random(200) < 0.2).astype(int)
    probability = np.clip(observed * 0.3 + rng.random(200) * 0.7, 0, 1)
    average_precision, curve = ev.precision_recall(probability, observed)
    assert len(curve) == 21
    assert curve[0]["recall"] == 0.0 and curve[-1]["recall"] == 1.0
    precisions = [point["precision"] for point in curve]
    assert all(a >= b for a, b in zip(precisions, precisions[1:]))
    assert average_precision == round(average_precision_score(observed, probability), 4)
    assert ev.precision_recall(probability, np.zeros(200, dtype=int)) == (None, None)


# ---------- tier counts ----------

SETTINGS = {"tier_target": "moderate", "thresholds": {"Watch": 1.5, "Alert": 2.0, "Warning": 3.0}, "drought_call_tier": "Alert"}


def counts(result: dict) -> tuple[int, int, int, int]:
    return result["hits"], result["misses"], result["false_alarms"], result["correct_negatives"]


def test_tier_counts_per_result() -> None:
    rows = [
        # District X, rate 0.1: 0.25 (Alert) hit, 0.35 (Warning) false alarm, 0.15 (Watch) miss, 0.05 correct negative.
        ("X", 2000, "historical_rate", 0.1, 1),
        ("X", 2001, "historical_rate", 0.1, 0),
        ("X", 2002, "historical_rate", 0.1, 1),
        ("X", 2003, "historical_rate", 0.1, 0),
        ("X", 2000, "logistic", 0.25, 1),
        ("X", 2001, "logistic", 0.35, 0),
        ("X", 2002, "logistic", 0.15, 1),
        ("X", 2003, "logistic", 0.05, 0),
        # District Y, rate 0: the season rate for 2000 is (0.1 + 0) / 2 = 0.05, so 0.1 is 2x (Alert): a hit.
        ("Y", 2000, "historical_rate", 0.0, 1),
        ("Y", 2000, "logistic", 0.1, 1),
    ]
    results = ev.score(predictions(rows), SETTINGS)
    assert counts(find(results, model_version="logistic", scope="overall")) == (2, 1, 1, 1)
    assert counts(find(results, model_version="logistic", scope="district", district="Y")) == (1, 0, 0, 0)
    reference = find(results, model_version="historical_rate", scope="overall")
    assert counts(reference) == (0, 3, 0, 2)
    for result in results:
        assert sum(counts(result)) == result["n"]


def test_drought_call_tier_comes_from_settings() -> None:
    rows = [("X", 2000, "historical_rate", 0.1, 1), ("X", 2000, "logistic", 0.15, 1)]
    watch = {**SETTINGS, "drought_call_tier": "Watch"}
    assert counts(find(ev.score(predictions(rows), SETTINGS), model_version="logistic", scope="overall")) == (0, 1, 0, 0)
    assert counts(find(ev.score(predictions(rows), watch), model_version="logistic", scope="overall")) == (1, 0, 0, 0)


def test_zero_rate_everywhere_in_a_season_raises() -> None:
    rows = [("X", 2000, "historical_rate", 0.0, 0), ("X", 2000, "logistic", 0.1, 0)]
    with pytest.raises(ValueError, match="no tier reference"):
        ev.score(predictions(rows), SETTINGS)
