# Feature: Data refresh

**From build-plan:** feature 17b
**Build attempt:** 1
**Branch:** feature/data-refresh
**Status:** verified

## Goal

Add a command, `python -m dropre_pipeline.refresh`. It brings the tracked
climate tables in `data/processed/` up to the latest month the sources have
published. Then `issue a forecast` (17a) has the climate month it needs. The
scheduled job (17c) will later run it before issuing a forecast. Today a person
runs it by hand and commits the changed tables.

The command works without any raw history on disk, because `data/raw/` is
gitignored and the CI runner (17c) will start empty. It downloads only the
months after the last stored one, averages them to districts and appends them.

## In scope

- **Move the district-averaging scripts into the pipeline package** so the
  refresh can import them. Today they sit outside it, and nothing references
  them:
  - `git mv data/district_rainfall.py pipeline/dropre_pipeline/district_rainfall.py`
  - `git mv data/district_era5land.py pipeline/dropre_pipeline/district_era5land.py`

  Fix the ERA5-Land script's import of the rainfall helpers, and take its
  default paths from `paths.py`. Their command lines keep working as
  `python -m dropre_pipeline.district_rainfall` and `... .district_era5land`.
  Their averaging code does not change.
- **CHIRPS v3, append mode.** Find the last month in
  `data/processed/rainfall_district.csv`, then try each later month up to the
  previous calendar month (UTC):
  - Download each month's Africa monthly GeoTIFF
    (`chirps-v3.0.YYYY.MM.tif`, the same file name as the stored `file`
    column) from the CHC server.
  - Average it to the 30 districts with `district_rainfall.build_weights` and
    `district_means`, with no cropland weights. Step 1 proves this matches the
    stored table.
  - Append rows in the table's existing columns and number format.
  - Stop at the first month the server does not have (HTTP 404). That is
    normal and the latest month. Any other failure fails the run.
- **ERA5-Land, append mode with re-fetch.** This is the user's choice. Each run
  re-downloads the last **3** stored months as well as every later month up to
  the previous calendar month, and replaces those 3 months in
  `data/processed/era5land_district_monthly.csv`. The last months are
  preliminary (ERA5T) and get revised.
  - It uses `cdsapi` with dataset `reanalysis-era5-land-monthly-means`,
    product `monthly_averaged_reanalysis`, and the same 4 variables and area
    (`-0.9;28.7;-3.0;31.0`, N/W/S/E) as the existing manifest.
  - It averages with `district_era5land` (`read_file`, `grid_from_coords`,
    `rows_for_month`).
  - A month CDS has not published yet is the normal end, as for CHIRPS. Step 2
    confirms how CDS reports that.
- **Credentials:** read `CDS_API_URL` and `CDS_API_KEY` from the environment,
  the names the overview fixes for the 17c secrets. When they are unset, fall
  back to `cdsapi`'s own `~/.cdsapirc`. Never print or write the key. Add both
  names, empty and commented, to `.env.example`.
- **Raw files and manifests:** downloads go to `data/raw/chirps3/monthly/` and
  `data/raw/era5land/monthly/` (gitignored). The command appends one row per
  downloaded file to that folder's tracked `manifest.csv`, following the
  existing ERA5-Land manifest. It creates the CHIRPS manifest with
  `file,month,url,retrieved_utc`.
- **Climate indices:** rerun `climate_indices.main()` unchanged. It rewrites
  `climate_indices.csv`.
- **Labels:** after the district tables are written, rerun
  `drought_labels.main()` unchanged. It rewrites `climate_district_monthly.csv`,
  `spi_district_monthly.csv` and `drought_labels_season.csv`.
  - SPI is refitted on all years, so earlier labels can change. The command
    prints how many already-existing (district, season, year) labels changed
    their moderate or severe flag, so the person committing can see it.
- **Order and failure:**
  1. Download and average both sources fully in memory, and validate them.
  2. Write the two district tables, each atomically (temporary file plus
     replace, as `drought_labels._write_csv` does).
  3. Run the indices, then the labels.

  If anything fails before step 2, no table changes. A failure after step 2
  leaves inputs that a rerun repairs. The command is idempotent: a second run
  with nothing new rewrites only the re-fetched ERA5-Land months, with the
  same values.
- **Pins:** add `cdsapi` and `netCDF4` to `pipeline/requirements.txt` at the
  installed versions (`cdsapi==0.7.7`; netCDF4 as `pip show` reports it). These
  two are the only new dependencies.
- Tests and a README section.

## Out of scope

- Scheduling, committing or publishing (17c). The command never runs git.
- Re-running evaluation, features, label checks or a forecast. The evaluation
  results stay as committed, even if labels shift.
- NDVI, station data (15) and 10-day in-season data (23).
- Cropland weighting. Step 1 decides it only as a check: on a mismatch the
  build stops.
- Backfilling or re-downloading the full history. Changing the averaging code,
  the SPI method or the labels' rules.

## Build loop

`workflow.stepReview` is `feature`. Build all the steps in order, then stop
once for review of the whole feature. `workflow.checkpointCommits` is
`disabled`, so do not make checkpoint commits. `/complete` makes the single
feature commit.

## Build steps

- [x] **1. Move the averaging scripts and prove CHIRPS averaging matches.**
  - `git mv` the two scripts into `dropre_pipeline/`, fix the import and
    default paths, and add `cdsapi` and `netCDF4` to `requirements.txt`.
  - In `refresh.py`, add the pure pieces:
    - `months_after(last, until)`: a list of `(year, month)`;
    - `chirps_url(year, month)`;
    - `average_chirps(tif_path, districts)`: returns rows in the
      `rainfall_district.csv` columns;
    - `append_months(table, new_rows, replace_from)`: drops stored rows from
      `replace_from` on, appends the new rows, and sorts as the file is sorted.
      It raises `ValueError` if a new month lacks any of the 30 districts, a
      key repeats, or the months after the stored ones are not contiguous.
  - Then run a one-off manual check, not a test. Download the stored month
    `2025-12` from CHC to a scratch folder, average it with `average_chirps`,
    and compare with the stored `rain_mm` for all 30 districts.

  *Done when* `tests/test_refresh.py` covers the month list, the URL,
  `append_months` (append, replace, and each error), and `average_chirps` on a
  tiny GeoTIFF written with rasterio in `tmp_path`, over two square test
  districts with known means. The manual check must show every district
  within 0.01 mm, the stored precision. **If any district differs, stop and
  ask the user:** the old table was then cropland-weighted, and the weights
  raster is missing.

- [x] **2. Download both sources.** Add:
  - `fetch_chirps(year, month, raw_dir)`: returns a path, or `None` on HTTP
    404, and appends a manifest row. It uses `urllib` with the same
    `User-Agent` as `climate_indices.fetch_text`.
  - `fetch_era5land(months, raw_dir, client)`: one CDS request per run for all
    months, saved as `era5land_monthly_<first>_<last>.nc`, plus a manifest row.
  - `era5_request(months)`: builds the request dictionary.
  - `cds_client()`: reads the environment variables, else uses the defaults.

  Confirm against the live CDS once, by hand, how a not-yet-published month is
  reported. It could be an error before download, or a file without that
  month. Handle it so that months after the last one returned are simply
  not stored. Record that in the README.
  *Done when* tests pass that monkeypatch the network:
  - a 404 stops the CHIRPS month loop without error;
  - another HTTP error raises `OSError`;
  - the CDS request names the dataset, the 4 variables, the area and the
    months;
  - `cds_client` takes URL and key from the environment;
  - `average_era5land` gives the right district means for a tiny NetCDF
    written with xarray in `tmp_path`, and keeps only the months it contains;
  - manifest rows are appended, and the header is written once.

- [x] **3. Command.** Add `refresh(...)` and `main()`. `main()` follows the
  order and failure rules above. It prints:
  - for each source, the months added or replaced and the new last month;
  - the indices' summary;
  - the labels' summary;
  - the count of existing labels whose flags changed.

  Known failures (`OSError`, `ValueError`, `KeyError`) print
  `refresh: failed: <message>` and exit 1 before any table is written.
  *Done when*:
  - a test with both fetchers monkeypatched shows: tables appended, the 3
    ERA5 months replaced, a no-new-data run leaving the rainfall table
    byte-identical, and a fetch failure leaving both tables byte-identical
    with exit 1;
  - the real command is run once. It should add CHIRPS and ERA5-Land months
    after December 2025 up to what the sources have, and the drought-label
    rebuild should succeed;
  - `python -m dropre_pipeline.forecast --season B --year 2027 --out-dir
    <scratch>` then succeeds when the climate table reaches December 2026, or
    fails naming the month still missing. Record which.

  The resulting `data/processed/` and manifest changes are part of this
  feature's diff for review.

- [x] **4. Document.** Add a "Data refresh" section to `pipeline/README.md`
  covering:
  - the command;
  - credentials (`CDS_API_URL`/`CDS_API_KEY`, or `~/.cdsapirc`);
  - what is downloaded and appended;
  - the 3-month ERA5T re-fetch;
  - the stop-at-latest rule for both sources;
  - that labels are rebuilt and may shift;
  - that committing is manual until 17c.

  Update the README's script references and `docs/progress-and-data.md` only
  where they name the old `data/` script paths or "cropland-weighted"
  wrongly, per step 1's result.
  *Done when* the section is there and its command matches the CLI.

## Files / areas

- `pipeline/dropre_pipeline/refresh.py` (new)
- `pipeline/tests/test_refresh.py` (new)
- `pipeline/dropre_pipeline/district_rainfall.py`, `district_era5land.py`
  (moved from `data/`)
- `pipeline/requirements.txt`, `.env.example`, `pipeline/README.md`,
  `docs/progress-and-data.md` (only if step 1 shows a wrong claim)
- Data written by the real run: `data/processed/rainfall_district.csv`,
  `era5land_district_monthly.csv`, `climate_indices.csv`,
  `climate_district_monthly.csv`, `spi_district_monthly.csv`,
  `drought_labels_season.csv`, `data/raw/*/monthly/manifest.csv`
- Reused unchanged: `climate_indices.main`, `drought_labels.main` and
  `_write_csv`, `paths.py` (`RAW_DIR`, `PROCESSED_DIR`, `BOUNDARIES_FILE`)

## Data / contracts

- **`rainfall_district.csv`:** existing columns
  `district, year, month, sub, file, rain_mm, valid_fraction`. `sub` is empty.
  `rain_mm` and `valid_fraction` have 3 dp. Sort order is unchanged from the
  current file. Rows are only appended.
- **`era5land_district_monthly.csv`:** existing columns. Floats have 4 dp, and
  missing values are empty. It is sorted by district, year and month. Only the
  last 3 stored months and any later months are replaced or added.
- **Every new month** has exactly 30 district rows. The stored months stay
  contiguous with no gaps. A partial month (missing districts) fails the run.
- **`data/raw/chirps3/monthly/manifest.csv`** (new, tracked):
  `file,month,url,retrieved_utc`. **`data/raw/era5land/monthly/manifest.csv`:**
  its existing columns `file,years,variables,area_NWSE,retrieved_utc`, with
  `years` holding the month range such as `2026-01..2026-11`. Both are
  append-only.
- **Secrets:** `CDS_API_URL`, `CDS_API_KEY` are environment only. They never
  appear in output, files or manifests.

## Testing

- `cd pipeline && python -m pytest`. The new tests need no network, no CDS
  account and no real data. Downloads are monkeypatched, and the rasters and
  NetCDF files are tiny files in `tmp_path`.
- The step 1 averaging comparison and the step 3 real run are manual checks
  that need network access and CDS credentials. Record their output in the
  handoff.

## Notes for the AI

- The ERA5-Land script imports `data.district_rainfall`. After the move, use
  `from dropre_pipeline import district_rainfall as dr`.
- The CHC path is `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/`.
  Confirm it in step 1 with the `2025-12` download. If the layout differs, use
  the listing the server shows. Do not guess other mirrors.
- New CDS NetCDF files may arrive zipped, or with a `valid_time` coordinate and
  an `expver` dimension. `district_era5land.read_file` already handles
  `valid_time` and extra length-1 dimensions. Request unarchived NetCDF.
- Do not keep the Africa GeoTIFFs after averaging if disk use matters. They
  are gitignored either way.
- `drought_labels.main()` and `climate_indices.main()` return exit codes; treat
  non-zero as failure.
- Count changed labels by comparing the label file before and after on the
  keys present in both.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13064,"specSha256":"9e9e8a2284e945f19bac44a77108397baf30b1431b09803ace6180fdb7d9cfaa","branch":"refs/heads/feature/data-refresh","head":"f718fb58fc927d45792871c5a507258665bcd3ab","baseRef":"refs/heads/main","baseCommit":"8880c0419b583c774976d1f9a204cbe1447777e0","sourceTree":"500e252821dbfecea51378d1fc5451a0df480af9","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** f718fb58fc927d45792871c5a507258665bcd3ab
**Base commit:** 8880c0419b583c774976d1f9a204cbe1447777e0
**Base ref:** refs/heads/main
**Spec hash:** 9e9e8a2284e945f19bac44a77108397baf30b1431b09803ace6180fdb7d9cfaa
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-16T17:54:21Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-16T17:57:40Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base refs/heads/main HEAD`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, base commit and spec hash match the request; only review.md differed)
- `cd pipeline && python -m pytest tests/test_refresh.py -q`: pass (18 passed)
- `python -m dropre_pipeline.district_rainfall --help` and `python -m dropre_pipeline.district_era5land --help`: pass (moved CLIs import and parse)
- Local data sanity script comparing base and target `data/processed/` CSVs via `git show`: pass
- Local recomputation of 2026-10 CHIRPS district means with `refresh.average_chirps` from the already-downloaded raw GeoTIFF: pass (30 districts, max difference 0.0)
- Full `cd pipeline && python -m pytest`: not run (optional, about 4 minutes)

### Evidence

- Reviewed the complete `8880c04..f718fb5` delta: `refresh.py`, `test_refresh.py`, the two moved averaging modules (only import, default-path and docstring changes; averaging code unchanged), `requirements.txt` (`cdsapi==0.7.7`, `netCDF4==1.7.5.1.post1`, matching `pip show`), `.env.example` (names only, empty and commented), `pipeline/README.md`, `docs/progress-and-data.md`, both manifests and the generated CSVs.
- `rainfall_district.csv`: 16200 -> 16500 rows, base file is a byte-exact prefix of the target, exactly 2026-01..2026-10 added with 30 rows each, same district order and 3 dp format, LF endings.
- `era5land_district_monthly.csv`: 16200 -> 16530 rows, 2026-01..2026-11 added with 30 rows each, every base line outside the 3 re-fetched months present verbatim, re-fetched 2025-10..2025-12 values unchanged, sorted by district/year/month.
- Climate, SPI and label tables gained only 2026-01..2026-10 (30 rows per month) or 30 new labels; 1 existing severe flag changed and 0 moderate, matching the README's "1 of 2,700".
- Manifests: CHIRPS created with `file,month,url,retrieved_utc` and 10 rows (2026-01..10); ERA5-Land gained one `2025-10..2026-11` row in its existing columns; no credentials in any file or message path.
- Security: URLs are built from integers only; key read from the environment or cdsapi's rc and never printed or written; raw downloads stay gitignored with only `manifest.csv` re-included.
- Performance: CHIRPS Africa GeoTIFFs are read through a cropped window; one CDS request per run; table work is linear in about 16k rows.

### Findings

- F-01 [P3] open: missing CDS configuration raises a bare `Exception` outside `main()`'s handler (refresh.py:259)

### Remaining risk

- Full pipeline test suite not run in this review (optional); only `tests/test_refresh.py` was executed.
- The step 1 live CHC comparison of stored 2025-12 and the step 3 live run were not reproduced (no network allowed); generated data were checked for format, counts and consistency only.
- A permanent CHC layout change would also return HTTP 404 and be reported as "added none" rather than failing, by the spec's stop-at-404 rule.
- A failed run after CHIRPS downloads still leaves appended rows in the tracked CHIRPS manifest, so a rerun records the same file twice (append-only by design).
- Dashboard run-state helper not invoked: this reviewer was limited to writing findings.md and review.md.

## Try it now

Run or do:

```sh
tail -n 1 data/processed/rainfall_district.csv data/processed/era5land_district_monthly.csv
```

Expected:

The rainfall table ends with `Nyamasheke,2026,10,,chirps-v3.0.2026.10.tif,192.406,1.000` and the ERA5-Land table with a `Rwamagana,2026,11,...` row.

This proves:

The refresh appended CHIRPS rainfall through October 2026 and ERA5-Land through November 2026 to the tracked district tables.
