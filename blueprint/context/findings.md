# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-01 [P3] open - Missing CDS credentials escape the refresh error handler

**File:** pipeline/dropre_pipeline/refresh.py:259
**Found:** 2026-12-16 by /audit (scope: current; lens: quality)
**Why it matters:** `fetch_era5land` calls `cds_client()` outside its `try`, and cdsapi 0.7.7's `get_url_key_verify` raises a bare `Exception("Missing/incomplete configuration file: ...")` when neither `CDS_API_URL`/`CDS_API_KEY` nor `~/.cdsapirc` supplies both values. That exception is not one of the `OSError`/`ValueError`/`KeyError` types `main()` catches, so the most likely operator or CI (17c) misconfiguration ends in a Python traceback instead of `refresh: failed: <message>`, and only after all CHIRPS months have been downloaded (and their manifest rows appended). Exit status is still 1 and no table is written, and the message names only the rc file path, so there is no data or secret exposure.
**Suggested fix:** Move `client = client or cds_client()` inside the existing `try` in `fetch_era5land` (so it is converted to `OSError`), and optionally build the client before the CHIRPS loop in `main()` so a missing configuration fails fast. Add a test where `cdsapi.Client` raises. No current requirement is lost.
**Resolution:**
