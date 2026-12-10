# Fix: Climate indices as CSV

**Type:** Fix
**Status:** verified
**Branch:** fix/climate-indices-as-csv

## The problem

Feature 7 changed the plan's storage to CSV and GeoJSON. Feature 6 still writes
the ONI and DMI series as `data/features/climate_indices.parquet`. That is the
only Parquet output in the pipeline. It sits in a gitignored folder, while every
other derived district table is a tracked CSV in `data/processed/`.

Where: `pipeline/dropre_pipeline/climate_indices.py` (`write_indices`),
`pipeline/dropre_pipeline/paths.py` (`CLIMATE_INDICES_FILE`), their tests, and
the "Climate indices" section of `pipeline/README.md`.

## The fix

- `CLIMATE_INDICES_FILE = PROCESSED_DIR / "climate_indices.csv"`. It sits next
  to the other processed CSVs and is tracked in git like them.
- `write_indices` writes CSV with `to_csv(index=False)`. It keeps the existing
  temp-file-then-`os.replace` write, so a failed run leaves the old file in place.
  - `month` is written as an ISO date (`1950-02-01`).
  - `value` uses the default float format, so no precision is lost.
  - The columns, row order, month convention and `main()` output stay unchanged.
- Run the command once to produce the tracked CSV.

Must not break:
- the month convention;
- the "old file is kept when a write fails" guarantee;
- tests that never touch the network.

Out of scope:
- removing `pyarrow` from the pins;
- deleting the old local `data/features/climate_indices.parquet`. It is
  gitignored, so the user can delete it by hand.

## Build steps

1. [x] **Switch to CSV.** Change `paths.py`, `write_indices`, and the README
   section, which gives the new path and format. Update the tests:
   - the round-trip test reads the file back with `pd.read_csv(path, parse_dates=["month"])`
     and compares it with `assert_frame_equal`;
   - the path test expects `PROCESSED_DIR` and `.csv`;
   - the failed-write test needs a new way to fail, because `to_csv` does not
     fail on an object column the way `to_parquet` did. Monkeypatch
     `DataFrame.to_csv` to raise.

   Run `python -m dropre_pipeline.climate_indices`.
   **Done when:** `python -m pytest` in `pipeline/` passes. The command writes
   `data/processed/climate_indices.csv` with header `index_name,month,value`,
   and both indices show the same row counts and month ranges as a fresh run of
   the old Parquet path would. At the time of writing, NOAA published up to
   2026-11 for ONI and 2026-05 for DMI.

## Verify

From `pipeline/`:
- `python -m pytest` passes.
- `python -m dropre_pipeline.climate_indices` prints both indices. After it,
  `data/processed/climate_indices.csv` opens as plain text with rows such as
  `nino34_oni,1998-01-01,2.37`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2702,"specSha256":"20006df140611ef11e3a09bc87858a9b9f265a7bd8789e548cc2f00c26a14bf2","branch":"refs/heads/fix/climate-indices-as-csv","head":"6b9b390d08acb74651ab80cf4c25a1999e2ea261","baseRef":"refs/heads/main","baseCommit":"6b9b390d08acb74651ab80cf4c25a1999e2ea261","sourceTree":"67ab854e39accd76d8346148c0e75a92c7e5b147","landing":"local-merge","absentOptional":[]} -->

## Try it now

From `pipeline/`, run:

```sh
python -m dropre_pipeline.climate_indices
```

Expected output:

```
Wrote 2799 rows to ...dataprocessedclimate_indices.csv
  iod_dmi: 1877 months, 1870-01 to 2026-05
  nino34_oni: 922 months, 1950-02 to 2026-11
```

Then `data/processed/climate_indices.csv` starts with `index_name,month,value` and contains `nino34_oni,1998-01-01,2.37`.
