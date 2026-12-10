# Feature: Drought labels

**From build-plan:** feature 7
**Build attempt:** 1
**Branch:** feature/drought-labels
**Status:** verified

## Goal

Turn the processed district climate data from features 4 and 5 into drought
labels. One pipeline command merges the rainfall and ERA5-Land tables. It adds
potential evaporation and computes monthly SPI and SPEI at 1, 3, 4, 6 and 12
months. From those it labels every district's Season A and Season B, from 1981
to 2025, as moderate-or-worse or severe-or-worse drought. Three CSV files come
out. The labels are what the models learn to predict. The monthly SPI and SPEI
are rainfall inputs for the models.

## In scope

- `python -m dropre_pipeline.drought_labels` reads
  `data/processed/rainfall_district.csv`,
  `data/processed/era5land_district_monthly.csv` and
  `data/boundaries/geoBoundaries-RWA-ADM2.geojson`, then writes three CSVs to
  `data/processed/`:
  - `climate_district_monthly.csv`: the merged monthly table plus `pet_mm`;
  - `spi_district_monthly.csv`: SPI and SPEI at 1, 3, 4, 6 and 12 months;
  - `drought_labels_season.csv`: one row per district, season and year.
- The merge prints how many rows matched. It warns, naming up to 10
  district/year/month keys, about rows found in only one of the two tables.
- Potential evaporation by the Thornthwaite method, from mean monthly
  temperature and each district's latitude.
- SPI with a gamma fit, allowing for months with zero rain. SPEI with a
  three-parameter log-logistic fit. Both are fitted per district and calendar
  month, against all years in the data.
- `PROCESSED_DIR` and `BOUNDARIES_FILE` constants in `paths.py`.
- Pin `scipy` in `pipeline/requirements.txt`. It is new to the pins, though
  scikit-learn already depends on it.
- Focused pytest tests and a README section.

## Out of scope

- Comparing labels with reported events or survey yields, and setting
  `check_status` beyond `unchecked` (feature 8).
- Choosing which SPI and SPEI columns the models use, and dating them before
  each issue date (feature 9).
- Switching feature 6's `climate_indices.parquet` to CSV. That is a separate `/fix`.
- Re-downloading or re-averaging any raw data. Season C.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review
of the whole feature. `workflow.checkpointCommits` is `disabled`: no checkpoint
commits between steps. `/complete` makes the one feature commit.

## Build steps

1. [x] **Dependency and paths.** Pin `scipy` in `pipeline/requirements.txt` at
   the version `scikit-learn==1.9.1` resolves to on Python 3.12. Use the README's
   container method. If Docker is not available, use the version pip resolves and
   say so in the handoff. Install it in the active environment. Add
   `PROCESSED_DIR = REPO_ROOT / "data" / "processed"` and
   `BOUNDARIES_FILE = REPO_ROOT / "data" / "boundaries" / "geoBoundaries-RWA-ADM2.geojson"`
   to `paths.py`, with matching tests in `test_paths.py`.
   **Done when:** `python -c "import scipy"` works and `python -m pytest tests/test_paths.py` passes.

2. [x] **Merge.** New module `dropre_pipeline/drought_labels.py` with
   `merge_climate(rain, era5) -> (DataFrame, MergeReport)`. It is an outer join
   on `district, year, month`. Matched rows are kept. Unmatched keys are counted
   and listed in the report, and left out of the merged table. Raise `ValueError`
   if the rainfall table has any non-empty `sub` value (dekad or pentad rows; this
   feature needs monthly data) or a duplicate key in either table.
   **Done when:** tests cover a full match, an unmatched district name reported
   on each side, and the `sub` and duplicate errors.

3. [x] **Potential evaporation.** Add `district_latitudes(geojson_path) -> dict[str, float]`.
   It reads the GeoJSON with the standard `json` module and returns the midpoint
   of each `shapeName` polygon's minimum and maximum latitude. Also add
   `thornthwaite_pet(temp_c, latitude, year, month) -> pet_mm`:
   - the heat index `I` comes from the district's mean temperature for each
     calendar month over all years;
   - day length follows FAO-56 equations 24 and 34, using the mid-month day of year;
   - `PET = 16 * (L/12) * (N/30) * (10*T/I)^a`, and 0 when `T <= 0`.

   Every rainfall district must have a latitude, or the step raises an error
   naming the missing district.
   **Done when:** tests show 12-hour days at the equator and PET rising with
   temperature. A hand-worked case matches within 1%, and a missing district raises.

4. [x] **SPI and SPEI.** Add `rolling_sum(series, n)`. It needs all `n` months
   and gives NaN otherwise, so the first `n-1` months of the record are NaN. Add
   `spi(values) -> values` and `spei(values) -> values` for one district and one
   calendar month:
   - **SPI:** a gamma fit (`scipy.stats.gamma`, location 0) on the non-zero
     totals. With `q` the share of zeros, `H = q + (1-q)·G(x)`, then `Φ⁻¹(H)`.
   - **SPEI:** a 3-parameter log-logistic in its generalized-logistic form, fitted by L-moments (as the SPEI R package does), on `P − PET`. Changed during build from a plain `scipy.stats.fisk` fit, which failed on balances skewed toward dry values.
   - The result is NaN when there are fewer than 10 non-NaN values, fewer than
     10 non-zero values for SPI, or the fit fails.
   - Clip the result to [−3.09, 3.09].

   Add `standardized_table(merged) -> DataFrame` that applies these per
   district, per scale (1, 3, 4, 6, 12) and per calendar month.
   **Done when:** tests on a seeded synthetic gamma sample give SPI with mean
   about 0 and standard deviation about 1 (within 0.15) that rises with rainfall.
   Zeros give a finite SPI. Too few values give NaN. The first `n-1` months are
   NaN. SPEI handles negative `P − PET`.

5. [x] **Season labels.** Add `season_labels(standardized) -> DataFrame`:
   - Season A takes `spi_4` and `spei_4` at December, which covers September to
     December rain. Season B takes `spi_3` and `spei_3` at May, covering March to May.
   - `drought_moderate_or_worse = spi <= -1.0` and
     `drought_severe_or_worse = spi <= -1.5`. Both flags are empty when `spi` is NaN.
   - `check_status = "unchecked"`.

   **Done when:** tests show the right month and scale chosen for each season,
   the flags exactly at the −1.0 and −1.5 boundaries, and NaN giving empty flags.

6. [x] **Command and real run.** `main()` loads the inputs and runs steps 2–5.
   It writes the three CSVs with floats to 4 decimals, each written to a temp
   file and then moved into place with `os.replace`. It prints the merge report,
   row counts, and the share of season rows flagged moderate or worse. A missing
   input file or a `ValueError` exits non-zero with a one-line message and
   writes no output. Run it on the real data.
   **Done when:** a `tmp_path` test of `main()` passes. On the real data, the
   merge reports 16,200 matched rows and no unmatched ones. Each monthly file
   has 16,200 rows and the labels file has 2,700. About 10–25% of season rows
   should be flagged moderate or worse; report the share actually seen. The full
   pipeline test suite passes.

7. [x] **Docs.** Add a "Drought labels" section to `pipeline/README.md`: the
   command, the three outputs and their columns, the season windows, the
   reference period and the methods.
   **Done when:** the README covers all of these.

## Files / areas

- `pipeline/dropre_pipeline/drought_labels.py` (new)
- `pipeline/dropre_pipeline/paths.py`, `pipeline/tests/test_paths.py`
- `pipeline/tests/test_drought_labels.py` (new)
- `pipeline/requirements.txt` (pin `scipy`), `pipeline/README.md`
- Outputs (tracked, like the other processed CSVs):
  `data/processed/climate_district_monthly.csv`,
  `data/processed/spi_district_monthly.csv`,
  `data/processed/drought_labels_season.csv`

## Data / contracts

Key column is `district`: the district name exactly as in the processed CSVs and
the boundary file's `shapeName`. All 30 names match today. The overview calls this
`district_id`. Months are integers 1–12. Floats are written with 4 decimals.

| File | Columns |
|---|---|
| `climate_district_monthly.csv` | `district, year, month, rain_mm, rain_valid_fraction, temp_c, dewpoint_c, rh_pct, vpd_kpa, soil_m3_l1, soil_m3_l2, valid_fraction_air, valid_fraction_soil, pet_mm` |
| `spi_district_monthly.csv` | `district, year, month, spi_1, spi_3, spi_4, spi_6, spi_12, spei_1, spei_3, spei_4, spei_6, spei_12` |
| `drought_labels_season.csv` | `district, season, year, spi, spei, drought_moderate_or_worse, drought_severe_or_worse, check_status` |

- `rain_valid_fraction` is the rainfall table's `valid_fraction`, renamed so it
  isn't confused with the ERA5 columns. The rainfall `sub` and `file` columns are dropped.
- **Season windows:** Season A is the September–December rains, Season B the
  March–May rains. `year` is the calendar year the rains fall in: Season A 2025
  means September to December 2025. NISR names seasons by agricultural year, so
  feature 8 may need to translate when it joins survey tables.
- **Reference period:** all years in the data (1981–2025), fitted per district
  and calendar month.
- SPI and SPEI cells may be empty: the first `n-1` months of each scale, or a
  failed fit. Flags are `True`, `False` or empty.
- Each run rewrites all three files whole. They are derived from the two input CSVs.

## Testing

Pytest in `pipeline/tests/test_drought_labels.py`, covering the merge and its
report and errors, latitude and PET, rolling sums, SPI and SPEI on seeded
synthetic data, season label selection and thresholds, and `main()` on small
`tmp_path` inputs. No test reads the real data files. The real run in step 6 is
a manual check, reported with its numbers.

## Notes for the AI

- Type hints on every function signature. Keep the maths in pure functions that
  take arrays or frames; only `main()` touches files.
- scipy fits may warn on hard samples. Catch the fit failure, return NaN for that
  district and month, and count those cases in the run summary. Do not hide them.
- **Leakage note for feature 9:** the SPI and SPEI fits use all years. That is
  fine for labels. Used as model inputs, they give test-year information to the
  fit, so feature 9 or 11 must refit within the training years or justify not
  doing so. Write this in the README section.
- Do not modify the input CSVs or the scripts under `data/`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10421,"specSha256":"ae016d7295464d9b3757e8fc6b7838b8d24e6f4d5074a2db928c5b21499e9c5f","branch":"refs/heads/feature/drought-labels","head":"daafc0a4adf8f82f95f362b3bd8140e56c87431c","baseRef":"refs/heads/main","baseCommit":"daafc0a4adf8f82f95f362b3bd8140e56c87431c","sourceTree":"5fdc55284ba6608048b5c5bbf70357e5e4964abd","landing":"local-merge","absentOptional":[]} -->

## Try it now

From `pipeline/`, run:

```sh
python -m dropre_pipeline.drought_labels
```

Expected output (about 10 seconds):

```
Merged 16200 matching district-month rows
Wrote 16200 rows to ...dataprocessedclimate_district_monthly.csv
Wrote 16200 rows to ...dataprocessedspi_district_monthly.csv
Wrote 2700 rows to ...dataprocesseddrought_labels_season.csv
  Season A: 13.3% moderate or worse, 7.1% severe or worse (1350 labelled of 1350)
  Season B: 15.3% moderate or worse, 8.2% severe or worse (1350 labelled of 1350)
```

Then in `data/processed/drought_labels_season.csv`, Kayonza Season B 2024 has `spi` -1.5254 and `drought_moderate_or_worse` True.
