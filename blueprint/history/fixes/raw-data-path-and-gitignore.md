# Fix: Raw data path and gitignore

**Type:** Fix
**Status:** verified
**Branch:** fix/raw-data-path-and-gitignore

## The problem

Raw data now lives in `data/raw/` (`data/district_era5land.py` and
`data/district_rainfall.py` use it), but the rest of the repo still says
`datasets/`, which no longer exists.

- `pipeline/dropre_pipeline/paths.py` has an uncommitted change pointing
  `RAW_DIR` at `data/raw/`, so `pipeline/tests/test_paths.py` still expects the
  old folder.
- `data/raw/` is not in `.gitignore`: nine ERA5-Land `.nc` files and their
  `manifest.csv` (about 2.5 MB) are committed and pushed, although raw data is
  meant to stay out of the repo.
- `AGENTS.md`, `blueprint/context/coding-standards.md` and `pipeline/README.md`
  name `datasets/`.

## The fix

Make `data/raw/` the one raw-data folder: keep the `paths.py` change, ignore the
folder, stop tracking the `.nc` files and correct the test and docs.

- `manifest.csv` stays tracked: it records the years, variables, area and
  retrieval time needed to download the files again.
- The local `.nc` files must survive. No script in the repo downloads them.
- Git history is not rewritten, so the old copies stay in past commits.
- A fresh clone will no longer include the `.nc` files. The tracked tables in
  `data/processed/` are unaffected.
- The survey workbook and the other tracked files in `data/` stay as they are.

## Build steps

- [x] **1. Move the raw-data folder to `data/raw/`.**
  - `paths.py`: keep `RAW_DIR = REPO_ROOT / "data" / "raw"`; the comment says
    raw downloads only (the survey workbook is not in this folder).
  - `test_paths.py`: expect `data/raw`.
  - `.gitignore`: add `data/raw/**`, `!data/raw/**/`, `!data/raw/**/manifest.csv`.
  - `git rm --cached` the nine `.nc` files (never plain `git rm`).
  - Replace `datasets/` in `AGENTS.md`, `coding-standards.md` and
    `pipeline/README.md`.

  *Done when:*
  - `cd pipeline && python -m pytest` passes.
  - `git ls-files data/raw` lists only `manifest.csv`.
  - `git check-ignore` ignores `data/raw/x.nc` and `data/raw/chirps3/x.tif`.
  - All nine `.nc` files are still on disk.
  - `git grep -n "datasets/" -- AGENTS.md pipeline blueprint/context/coding-standards.md`
    finds nothing.

## Landing note for `/complete`

Merging a commit that untracks files **deletes them from the working tree** when
`main` is checked out and the merge applied. Before merging, copy `data/raw/` to
a folder outside the repo; after merging, restore any missing `.nc` files and
confirm all nine match the copy.

## Verify

1. Run `cd pipeline && python -m pytest`: all tests pass.
2. Run `git status`: no `.nc` files appear as untracked.
3. Open `data/raw/era5land/monthly/`: the nine `.nc` files are there, both before
   and after `/complete`.

## Try it now

Run or do:

`git ls-files data/raw`

Expected:

Only `data/raw/era5land/monthly/manifest.csv`.

This proves:

Git no longer tracks the raw ERA5-Land files.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2956,"specSha256":"5f50afb09f94e74241462737bf6e4bb3dd656575801fe3bfa42b9701778dbab6","branch":"refs/heads/fix/raw-data-path-and-gitignore","head":"acc939109165454fd3a11aea76283f620275fbdc","baseRef":"refs/heads/main","baseCommit":"acc939109165454fd3a11aea76283f620275fbdc","sourceTree":"ed0168dc2c8da90762159b99156063857075b8be","landing":"local-merge","absentOptional":[]} -->
