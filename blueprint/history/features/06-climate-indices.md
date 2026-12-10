# Feature: Climate indices

**From build-plan:** feature 6
**Build attempt:** 1
**Branch:** feature/climate-indices
**Status:** verified

## Goal

Add the two large-scale climate drivers the models will use: the El Niño signal
(Niño 3.4 Oceanic Niño Index, ONI) and the Indian Ocean Dipole Mode Index (DMI).
A pipeline module downloads NOAA's public text files, parses them into the
`ClimateIndex` table from the overview (`index_name`, `month`, `value`), and
writes one Parquet file the later label, feature and model steps read.

## In scope

- New module `pipeline/dropre_pipeline/climate_indices.py` with:
  - pure parsers for the ONI and DMI text formats (no network, unit-tested);
  - a combine step that builds one long, sorted, de-duplicated table;
  - a download step using the standard library (`urllib.request`), with a timeout;
  - a command-line entry point, `python -m dropre_pipeline.climate_indices`,
    that downloads both files and writes the Parquet output.
- A `CLIMATE_INDICES_FILE` path constant in `pipeline/dropre_pipeline/paths.py`.
- Focused pytest tests with small inline fixture text.
- A short "Climate indices" section in `pipeline/README.md`: sources, the
  month convention, and the run command.

## Out of scope

- Using the indices as model inputs, lagging them, or computing `known_at`
  dates (feature 9).
- District data, SPI/SPEI, or any other dataset (features 3, 4, 5, 7).
- Scheduling the download (feature 17) and serving the indices over the API (feature 26).
- Caching the raw text files on disk. The output is re-created from the
  source in one run, so the raw files are not kept.
- New dependencies. `pandas` and `pyarrow` are already pinned.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review
of the whole feature. `workflow.checkpointCommits` is `disabled`: no checkpoint
commits between steps. `/complete` makes the one feature commit.

## Build steps

1. [x] **ONI parser.** Add `climate_indices.py` with `parse_oni(text: str) -> pandas.DataFrame`.
   Parse the CPC `oni.ascii.txt` format: header `SEAS YR TOTAL ANOM`, then rows
   such as `DJF 1950 24.72 -1.53`. Keep `ANOM` as `value`. Set `month` to the
   **last** month of the three-month window (see Data / contracts). This includes the
   `NDJ` rollover: `NDJ 1950` ends in January 1951. Raise `ValueError` that names the
   line when the header is missing, a season code is unknown, or a row does not
   have four fields.
   **Done when:** `python -m pytest tests/test_climate_indices.py` passes tests for
   a normal row, the `DJF` and `NDJ` year mapping, and a malformed row.

2. [x] **DMI parser.** Add `parse_dmi(text: str) -> pandas.DataFrame` for the NOAA PSL
   `dmi.had.long.data` format: a first line `<first_year> <last_year>`, then one
   row per year of `year` followed by 12 monthly values, then a missing-value
   line (`-9999` or similar) and description text. Read only the year rows the
   first line announces. Drop values equal to the missing value. Raise
   `ValueError` when a year row is missing or does not hold 12 values.
   **Done when:** tests cover a two-year fixture with one missing value (it is
   dropped), the trailer text being ignored, and a short year row raising.

3. [x] **Combine and write.** Add `combine(oni, dmi) -> pandas.DataFrame` that
   concatenates both series, sorts by `index_name` then `month`, and raises
   `ValueError` on a duplicate `(index_name, month)` pair. Add
   `write_indices(df, path)` that writes Parquet, creating the parent folder.
   Add `CLIMATE_INDICES_FILE = FEATURES_DIR / "climate_indices.parquet"` to
   `paths.py`.
   **Done when:** tests show sorted output, the duplicate check raising, and a
   Parquet round trip through `tmp_path` keeping column names and dtypes. The
   `paths.py` test asserts the new constant sits under `data/features`.

4. [x] **Download and CLI.** Add `fetch_text(url: str, timeout: float = 30) -> str`
   (`urllib.request`, UTF-8 decode, a non-2xx status raises) and a `main()` run
   by `python -m dropre_pipeline.climate_indices`. `main()` fetches both URLs,
   parses, combines, writes `CLIMATE_INDICES_FILE`, and prints the row count and
   the first and last month for each index. A download or parse failure exits
   non-zero with a one-line message naming the source, and leaves any existing
   output file untouched: write to a temp file in the same folder, then
   `os.replace`. Run it once by hand and confirm the live formats still match
   the parsers. If a format differs, adjust the parser and its fixture.
   **Done when:** the manual run writes `data/features/climate_indices.parquet`
   with both indices covering at least 1981 to the latest published month.
   The full pipeline test suite passes. Tests do not touch the network.

5. [x] **Docs.** Add the "Climate indices" section to `pipeline/README.md`.
   **Done when:** the README names both source URLs, the month convention, and
   the run command.

## Files / areas

- `pipeline/dropre_pipeline/climate_indices.py` (new)
- `pipeline/dropre_pipeline/paths.py` (add `CLIMATE_INDICES_FILE`)
- `pipeline/tests/test_climate_indices.py` (new)
- `pipeline/tests/test_paths.py` (cover the new constant)
- `pipeline/README.md`
- Output: `data/features/climate_indices.parquet` (gitignored, re-creatable)

## Data / contracts

Sources (public, no key):

- ONI: `https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt` (NOAA CPC,
  ERSSTv5, three-month running mean of Niño 3.4 anomalies).
- DMI: `https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data`
  (NOAA PSL, HadISST1-based monthly Dipole Mode Index).

Output `climate_indices.parquet`, one row per index per month:

| Column | Type | Rule |
|---|---|---|
| `index_name` | string | `nino34_oni` or `iod_dmi` (overview enum) |
| `month` | date (`datetime64`, first day of month) | see convention below |
| `value` | float64 | ONI anomaly in °C; DMI in °C; never the missing sentinel |

- Unique on `(index_name, month)`, sorted by `index_name` then `month`.
- **Month convention:** `month` is the last calendar month whose data went into
  the value. For DMI that is the month itself. For ONI it is the last month of
  the three-month window: `DJF 1950` becomes 1950-02-01 and `NDJ 1950` becomes
  1951-01-01. This is not CPC's centre-month label. It was chosen so that
  feature 9 can treat a value as unavailable until its `month` has ended (plus a
  publication lag). No later step can then read a month from the future by mistake.
- Each run rewrites the file whole. It is derived data, not an archive.

## Testing

Pytest in `pipeline/tests/test_climate_indices.py`, covering the parsers, the
year rollover, missing-value handling, malformed input, the combine and
duplicate check, and the Parquet round trip. Fixtures are inline strings. No
test makes a network call. The live download in step 4 is a one-time manual
check, and the reviewer should not treat it as automated evidence.

Observed while specifying: `python -m pytest` in `pipeline/` currently fails
with `No module named pytest` in the active `myvenv`. Run
`pip install -r requirements.txt` from `pipeline/` before step 1.

## Notes for the AI

- Keep parsing pure and separate from I/O so it can be tested offline.
- Type hints on every function signature (coding standards). No new dependencies.
- Do not write into `datasets/`: `.gitignore` does not list it yet, so raw files
  there could be committed by accident. This feature keeps no raw files.
- The existing ad-hoc scripts under `data/` (`district_rainfall.py`,
  `district_era5land.py`) are unrelated. Leave them alone.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":7643,"specSha256":"d0b5790b51fa34b89222aed4ab253b25b685d476854dc2ad84be753629b7f973","branch":"refs/heads/feature/climate-indices","head":"c737289887f39ce930eeee16f11a5f06a7a8fabd","baseRef":"refs/heads/main","baseCommit":"c737289887f39ce930eeee16f11a5f06a7a8fabd","sourceTree":"afdab72a83074f6877ef9eaa6b86c1368687a385","landing":"local-merge","absentOptional":[]} -->

## Try it now

From `pipeline/`, run:

```sh
python -m dropre_pipeline.climate_indices
```

Expected output (end months advance as NOAA publishes):

```
Wrote 2799 rows to ...dataeaturesclimate_indices.parquet
  iod_dmi: 1877 months, 1870-01 to 2026-05
  nino34_oni: 922 months, 1950-02 to 2026-11
```
