# Fix: Missing CDS credentials traceback

**Type:** Fix
**Status:** verified
**Branch:** fix/missing-cds-credentials-traceback
**Fixes:** F-01

## The problem

`python -m dropre_pipeline.refresh` ends in a Python traceback when no CDS
credentials are configured: neither `CDS_API_URL`/`CDS_API_KEY` in the
environment nor `~/.cdsapirc`. That's the likely misconfiguration for the
scheduled job (#17c) if the repository secrets are missing.

- `cds_client()` (`pipeline/dropre_pipeline/refresh.py:247`) builds
  `cdsapi.Client(...)`. cdsapi 0.7.7 raises a bare `Exception("Missing/incomplete
  configuration file: ...")` when it cannot find both values.
- `fetch_era5land()` calls `cds_client()` outside its `try`, so that exception
  is not converted to `OSError`, and `main()` catches only
  `OSError`/`ValueError`/`KeyError`.
- `main()` creates the client only when the ERA5-Land step runs, after every
  CHIRPS month has been downloaded and its manifest row appended. The run
  wastes minutes and leaves `data/raw/chirps3/monthly/manifest.csv` rows before
  failing.

The exit status is already 1 and no table is written; the defect is the
traceback and the late failure.

## The fix

- `cds_client()` wraps the `cdsapi.Client(...)` construction and converts any
  exception into `OSError(f"CDS client: {error}")` (chained with `from error`).
  cdsapi raises plain `Exception`s, as the existing comment in
  `fetch_era5land` notes, so the catch stays broad but limited to that one call.
  The message is cdsapi's own text, which names the rc file path and never the
  key. Do not add the key or URL to the message.
- `main()` creates the client first, inside its existing `try`, before
  `update_rain`. It passes the client to `fetch_era5land(months, client=client)`.
  A missing configuration then prints `refresh: failed: CDS client: ...` and
  exits 1 before any download or manifest write.
- `fetch_era5land()` keeps its `client=None` default; with `cds_client()` now
  raising `OSError`, its fallback path is covered too. No other change there.

Must not break:

- The environment-then-`~/.cdsapirc` behaviour of `cds_client()`
  (`test_cds_client_reads_the_environment`).
- The CHIRPS-only and ERA5-Land flows and the "nothing written unless both
  sources succeed" rule.
- The `command` fixture in `tests/test_refresh.py` replaces `fetch_era5land`
  with `lambda months: "file.nc"`. Update it to accept the `client` keyword and
  stub `rf.cds_client` so the tests never construct a real cdsapi client.

No new dependency, configuration, or retry.

## Build steps

- [x] **1. Fail cleanly and early on missing CDS credentials.** Apply the fix
  above in `pipeline/dropre_pipeline/refresh.py`. In
  `pipeline/tests/test_refresh.py`:
  - update the `command` fixture as described;
  - add a test where `cdsapi.Client` raises
    `Exception("Missing/incomplete configuration file: /home/x/.cdsapirc")`, and
    `rf.cds_client()` then raises `OSError` whose message contains that text;
  - add a command test where `rf.cds_client` raises that `OSError`: `rf.main()`
    returns 1, stderr starts with `refresh: failed: CDS client:`, and the stubbed
    `fetch_chirps` is never called.
  - Before relying on it, confirm by reading the installed cdsapi 0.7.7 source
    that the missing-config error is raised from `Client.__init__`. If it is
    raised later, at `retrieve`, the `fetch_era5land` wrapping already covers it,
    but then the early-failure check needs a different trigger. Stop and revise
    this spec rather than guessing.

  **Done when** `cd pipeline && python -m pytest tests/test_refresh.py` passes,
  including the two new tests. A local run with credentials unset prints one
  `refresh: failed: CDS client: ...` line and no traceback. Check it with
  `CDS_API_URL= CDS_API_KEY= HOME=<empty temp dir> python -m dropre_pipeline.refresh`,
  or the Windows equivalent with `USERPROFILE`. It must make no network
  request: it fails before the first download.

## Verify

- `cd pipeline && python -m pytest` passes: all existing tests plus the two new
  ones (223 before this fix).
- Missing credentials print one clean error line and exit 1 before any CHIRPS
  download, with no manifest row added.
- `pipeline/README.md` needs no change. Its Credentials paragraph stays
  accurate. Optionally add one sentence there saying a missing configuration
  fails before any download.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4399,"specSha256":"15b7c03021740fa65fc856f127523a7c7b3a7797847546b0a2e00d789e169b64","branch":"refs/heads/fix/missing-cds-credentials-traceback","head":"e531cfa8ec3cae2c803bc61eb851293e822fd1bb","baseRef":"refs/heads/main","baseCommit":"557d70b6f4330e11dbd685671a46f562f946399e","sourceTree":"04cfef0cc0be7f3268c7bd7c6c8cfda0ce9760cb","landing":"local-merge","absentOptional":[]} -->

## Findings

### missing-cds-credentials-traceback/F-01 [P3] closed - Missing CDS credentials escape the refresh error handler

**File:** pipeline/dropre_pipeline/refresh.py:259
**Found:** 2026-12-16 by /audit (scope: current; lens: quality)
**Why it matters:** `fetch_era5land` calls `cds_client()` outside its `try`, and cdsapi 0.7.7's `get_url_key_verify` raises a bare `Exception("Missing/incomplete configuration file: ...")` when neither `CDS_API_URL`/`CDS_API_KEY` nor `~/.cdsapirc` supplies both values. That exception is not one of the `OSError`/`ValueError`/`KeyError` types `main()` catches, so the most likely operator or CI (17c) misconfiguration ends in a Python traceback instead of `refresh: failed: <message>`, and only after all CHIRPS months have been downloaded (and their manifest rows appended). Exit status is still 1 and no table is written, and the message names only the rc file path, so there is no data or secret exposure.
**Suggested fix:** Move `client = client or cds_client()` inside the existing `try` in `fetch_era5land` (so it is converted to `OSError`), and optionally build the client before the CHIRPS loop in `main()` so a missing configuration fails fast. Add a test where `cdsapi.Client` raises. No current requirement is lost.
**Resolution:** fixed on `fix/missing-cds-credentials-traceback`: `cds_client()` converts cdsapi construction errors to `OSError("CDS client: ...")`, and `refresh.main()` builds the client before any download and passes it to `fetch_era5land`. Tests: `test_cds_client_turns_a_missing_configuration_into_oserror`, `test_command_fails_cleanly_before_downloading_without_cds_credentials`. Awaiting `/audit` re-review. Closed 2026-12-16 by independent /audit (scope: current; lenses: quality, security, performance, tests; target e531cfa): re-examined `refresh.py:247-260,368-381`. cdsapi 0.7.7 raises the missing-config `Exception` from `Client.__new__` via `get_url_key_verify` (message names only the rc path), now converted to `OSError("CDS client: ...")` inside a try that wraps only the constructor; `main()` builds the client first inside its existing `try`, so the run prints `refresh: failed: CDS client: ...` and exits 1 before any file read or download. `update_era5` always fetches, so early construction adds no client that was not already built. Both new tests pass, and a direct `cds_client()` call with credentials unset raised `OSError` with the cause chained. No new defect.

## Independent review

**Status:** passed
**Target commit:** e531cfa8ec3cae2c803bc61eb851293e822fd1bb
**Base commit:** 557d70b6f4330e11dbd685671a46f562f946399e
**Base ref:** main
**Spec hash:** 15b7c03021740fa65fc856f127523a7c7b3a7797847546b0a2e00d789e169b64
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-16T19:13:28Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-16T19:18:29Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `557d70b6f4330e11dbd685671a46f562f946399e..e531cfa8ec3cae2c803bc61eb851293e822fd1bb` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD` / `git merge-base main HEAD` / `sha256sum blueprint/context/current-feature.md` / `git status --porcelain`: pass (HEAD, base, spec hash match; only review.md dirty)
- `cd pipeline && python -m pytest -q tests/test_refresh.py`: pass (20 passed)
- `cd pipeline && python -m pytest -q`: pass (225 passed, 2 warnings)
- `python -c "rf.cds_client()"` with CDS_API_*/CDSAPI_* unset and CDSAPI_RC pointing at a missing file (no network: cdsapi raises in `Client.__new__`): pass (OSError "CDS client: Missing/incomplete configuration file: <path>", cause chained)

### Evidence

- Delta 557d70b..e531cfa touches `pipeline/dropre_pipeline/refresh.py`, `pipeline/tests/test_refresh.py`, and Blueprint context only; reviewed against the active Fix spec (Fixes: F-01).
- cdsapi 0.7.7 `api.py:48-69,280-287`: the missing-config error is raised from `Client.__new__` via `get_url_key_verify`, with a message naming only the rc path. Other construction errors (`read_config` I/O or decode errors, `int(verify)`) cannot carry the key, and the LegacyClient key is only debug-logged with `debug=False`. The key cannot reach the `OSError` message.
- `refresh.py:255-260`: the broad `except Exception` wraps only the `cdsapi.Client(...)` call; `import cdsapi` stays outside it. `fetch_era5land`'s `client or cds_client()` fallback now also raises `OSError`.
- `refresh.py:373,378`: the client is built first inside the existing `try` and passed to `fetch_era5land`. `update_era5` always calls fetch (it re-fetches the stored months), so every successful run built a client before; only the order changes. With valid credentials, `ecmwf.datastores.Client.__attrs_post_init__` makes one messages request whose errors it turns into warnings; that request existed before and now happens earlier.
- Tests: the `command` fixture stubs `rf.cds_client` and accepts `client=` (`test_refresh.py:370-371`); the new command test asserts exit 1, the `refresh: failed: CDS client:` prefix, no `fetch_chirps` call, an unchanged rain table, and no indices or labels run.
- F-01 moved `fixed` -> `closed` in findings.md.

### Findings

- None (F-01 closed; F-02 is an unrelated pre-existing unverified P2, not re-examined)

### Remaining risk

- The spec's manual check (`python -m dropre_pipeline.refresh` with credentials unset) was not run, per reviewer instructions; the direct `cds_client()` call and the command test stand in for it.
- No lint or format command is declared for `pipeline/`; style was checked only by reading.

## Try it now

Run or do (Git Bash, from the repository root; nothing is downloaded):

```sh
cd pipeline
d=$(mktemp -d)
env -u CDS_API_URL -u CDS_API_KEY -u CDSAPI_URL -u CDSAPI_KEY HOME="$d" USERPROFILE="$d" CDSAPI_RC="$d/.cdsapirc" python -m dropre_pipeline.refresh; echo "exit=$?"
```

Expected:

```
refresh: failed: CDS client: Missing/incomplete configuration file: <temp dir>/.cdsapirc
exit=1
```

No traceback, and `git status` shows no changed manifest.

This proves:

A refresh with no CDS credentials fails with one clear line before any CHIRPS download (the F-01 repair).
