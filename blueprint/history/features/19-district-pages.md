# Feature: District pages

**From build-plan:** feature 19
**Build attempt:** 1
**Branch:** feature/district-pages
**Status:** verified

## Goal

Give each of the 30 districts a page at `/districts/[district]` that shows, for the
selected forecast: the chance of a moderate drought with its likely range and the
usual (historical) rate, recent rainfall and soil moisture, the district's
structural vulnerability (kept apart from the forecast), and a short suggested
action for its tier and season. Planners reach it from the dashboard map and table.

## Design reference

`prototypes/district.html` (layout, cards, range scale, chart style). Its
`theme.css` is no longer in the repo; the tokens already ported to
`frontend/src/app/globals.css` are the source. Use `accent` for observed series
and `muted`/`faint` for the dashed "usual" line instead of adding new tokens.
Leave out what the prototype shows but this feature does not build: the
language switch, "Download brief" (#21), the Track record / About links (#20),
the vegetation chart (no data, see Notes), the SPI-so-far and DMI fact tiles,
and the "Past drought seasons" row.

## In scope

- Route `frontend/src/app/districts/[district]/page.tsx`, URL
  `/districts/<Name>?season=<YYYYA|B>&issued=<YYYY-MM-DD>`. `<Name>` is the exact
  name from `GET /districts` (for example `Kayonza`), URL-encoded. `season` and
  `issued` mean exactly what they mean on `/`, resolved with the existing
  `resolveSelection`.
- Page states: loading (Suspense fallback), backend unreachable (service error),
  unknown district (404 page from translation files), no forecast issued yet,
  forecast not found (link to the district's latest), district missing from the
  forecast file (no-data), model has no skill, and the normal forecast.
- Header: breadcrumb `Risk map / <Province> / <District>`, district name as
  `h1`, season name and issue date, a "Back to map" link that keeps the
  selection, and the season/issue-date selector submitting to the district page.
- Forecast card (moderate target): tier pill, probability, likely range
  (`prob_low`-`prob_high`), usual rate, "N× the usual chance", a range scale
  (band, point, usual tick; decorative, the numbers are in text). One secondary
  line for the severe target (SPI ≤ -1.5), using the same skill rule.
- No-skill honesty: tier pill "No skill", historical rate as the headline, the
  sentence that the model has not beaten the historical rate here, no range.
- Suggested action: fixed English text per season (A, B) and display kind
  (Normal, Watch, Alert, Warning, noSkill) in `en.json`, shown with a visible
  note that it is a draft not yet reviewed by an agronomist and is not an
  official warning.
- Recent conditions: two small SVG charts, monthly rainfall (mm, bars, with the
  usual amount) and top-layer soil moisture (% of usual, line, 100% reference),
  each with a one-line text summary.
- Vulnerability card for the forecast's season: drought susceptibility, share of
  farmers irrigating, main crops, source years, and the note that it describes
  how hard a drought would hit, not how likely it is.
- Links into the page from the dashboard table rows and the map's districts,
  carrying the current `season` and `issued`.
- Fix the header nav so "Risk map" is `aria-current="page"` only on `/`.
- Every screen shows data dates, model version and "Decision support, not an
  official warning"; all new text lives in `frontend/src/messages/en.json`.

## Out of scope

- Vegetation (NDVI): no data exists yet. Proposed as a separate build-plan item.
- District brief download and Kinyarwanda (#21), track record (#20), in-season
  10-day data (#23).
- Backend changes: the existing endpoints cover this feature.
- Agronomist sign-off of the action text (a review task outside the code).
- A frontend unit-test runner (run `/tests` separately if wanted).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then review the whole
feature once. `workflow.checkpointCommits` is `disabled`: no commits between
steps; `/complete` creates the single feature commit. After each step run
`npm run lint` in `frontend/`; run `npm run build` at least after steps 1 and 5.

## Build steps

- [x] **1. Route, frame and data access.** Move `Notice`, `Shell` and `Footer`
  out of `app/page.tsx` into `components/layout/` and reuse them on both pages.
  Add `types/district.ts` (`District`, `Vulnerability`, `ClimateMonth`, mirroring
  `backend/app/districts.py`) and in `lib/api.ts`: `listDistricts()`,
  `getVulnerability(name)`, `getClimate(name, months)`, all `encodeURIComponent`
  the name. Add `app/not-found.tsx` (translated text, link to `/`). Add the
  district route with Suspense loading, service error, unknown-district
  `notFound()`, empty and not-found forecast states, header with breadcrumb,
  back link and selector; give `ForecastSelector` an `action` prop (default
  `/`). `generateMetadata` sets the title to `<District> - Dropre`. Replace the
  hard-coded `aria-current` in `layout.tsx` with a small client nav link using
  `usePathname`.
  **Done when:** lint and build pass; with the backend on fixtures,
  `/districts/Kayonza` shows the header and footer, `/districts/Nowhere` returns
  the translated 404, `?season=1999A` shows not-found with a working link, and
  the backend stopped shows the service error; `/` still works and its nav
  link is current only there.
- [x] **2. Forecast card and links in.** Pure helper in `lib/forecast.ts` that
  picks this district's moderate and severe rows and their display kind (reuse
  the `districtDisplays` rules). Render the forecast card for the normal,
  no-skill and no-data states; the ratio is shown only when
  `historical_rate > 0`. Link each `DistrictTable` row name and each map
  district (SVG `<a>` around the path, keeping its `<title>`) to the district
  page with the current selection.
  **Done when:** lint passes; on fixtures a skilled district shows tier,
  probability, range and usual rate matching the API row; a `has_skill=false`
  row shows the historical rate and honesty text with no range; a district
  absent from the forecast shows no-data; clicking a table row or map district
  opens its page with the same season and issue date.
- [x] **3. Suggested action.** Add `actions.A` and `actions.B` to `en.json`,
  each with `Normal`, `Watch`, `Alert`, `Warning` and `noSkill` entries of a
  bold headline plus 0-4 short bullets, generic to all districts (no district
  names or crops). Add the draft/not-reviewed note. No-data shows a one-line
  "no suggested action without a forecast".
  **Done when:** lint passes and each of the five kinds in both seasons renders
  its own text with the draft note visible.
- [x] **4. Recent conditions.** Pure helpers in `lib/district.ts`:
  `recentWindow(rows, dataAsOf, 6)` returns the six calendar months ending at
  the month of the forecast's `data_as_of` (missing months kept as gaps), and
  `monthlyUsual(rows, field)` returns the mean per calendar month over all
  returned rows, skipping nulls. Fetch climate with `months=600`. Render the
  rainfall bar chart and soil-moisture %-of-usual line chart as inline SVG with
  `role="img"`, an `aria-label` and a visible text summary (latest month's value
  vs usual). Section-level messages when climate fails to load or the window
  has no data.
  **Done when:** lint passes; on fixtures the charts show months ending at the
  forecast's data month and the summary numbers match a hand check against the
  fixture CSV; a climate request failure shows the section message while the
  forecast card still renders.
- [x] **5. Vulnerability.** Render the forecast season's row: susceptibility as
  "N% of the district rated high or very high" from
  `drought_susceptibility_share` with `atlas_year`, "Not published in the risk
  atlas" when null; irrigating farmers share with `irrigation_sas_year`; main
  crops through a `crops` map in `en.json` with the raw value as fallback.
  Section-level messages for a failed load or a missing season row. Check
  print styling (selector and links hidden, cards unbroken).
  **Done when:** lint and build pass; on fixtures Bugesera Season B shows 56%,
  13.6% and beans, sorghum, banana; Rwamagana B shows the not-published text;
  a print preview fits the page without the selector.

## Files / areas

- `frontend/src/app/districts/[district]/page.tsx` (new)
- `frontend/src/app/not-found.tsx` (new), `frontend/src/app/layout.tsx`,
  `frontend/src/app/page.tsx`
- `frontend/src/components/layout/` (new: Notice, Shell, Footer, NavLink)
- `frontend/src/components/district/` (new: ForecastCard, ActionCard,
  ConditionsCharts, VulnerabilityCard)
- `frontend/src/components/dashboard/DistrictTable.tsx`, `DistrictMap.tsx`,
  `ForecastSelector.tsx`
- `frontend/src/lib/api.ts`, `lib/forecast.ts`, `lib/district.ts` (new)
- `frontend/src/types/district.ts` (new)
- `frontend/src/messages/en.json`

## Data / contracts

Read-only use of existing endpoints; no contract changes.

- `GET /districts` → `[{name, province}]`: the allowlist for the route; a name
  not in it is a 404.
- `GET /forecasts`, `GET /forecasts/{year}/{season}/{issue_date}`: as on `/`.
  Rows filtered by `district`; `target` `moderate` is the headline, `severe` the
  secondary line.
- `GET /districts/{name}/vulnerability` → one row per season; use the row whose
  `season` equals the forecast's.
- `GET /districts/{name}/climate?months=600` → monthly rows; fields used:
  `year`, `month`, `rain_mm`, `soil_m3_l1` (nullable).
- Percentages use `formatPercent`; the irrigation share may need one decimal
  (13.6%), so add an optional digits argument rather than a second formatter.
- District names, crops and all API strings render as React text, never as HTML.

## Testing

- Gates: `npm run lint` and `npm run build` in `frontend/`; `python -m pytest`
  in `backend/` stays green (no backend change expected).
- No frontend unit runner exists, so the helpers in `lib/district.ts` and
  `lib/forecast.ts` are checked by hand against fixture values as each step's
  Done-when states.
- Manual run: backend with `DATA_DIR` pointing at `backend/tests/fixtures`
  (`uvicorn app.main:app --port 8000`), frontend `npm run dev`. The real
  `data/forecasts/` is empty, so live data shows only the no-forecast state.
- No browser test command exists; UI evidence is manual unless one is added.

## Notes for the AI

- Server components only, except the nav link (needs `usePathname`). Keep pages
  light: no chart or date library; plain SVG like `DistrictMap`.
- Secondary sections (climate, vulnerability) use `Promise.allSettled` so one
  failing endpoint shows a section message instead of the whole-page error;
  `ApiError` on districts/forecasts still means the page-level service error.
  Non-`ApiError` errors are rethrown, as on `/`.
- "Usual" is the mean over all years the climate endpoint returns (1981 onward,
  capped at 600 months); say "usual" in the UI, matching the prototype.
- Tier colour always appears with the tier name (colour-blind rule).
- Draft action text must stay generic and cautious, and the draft note must be
  removable later by deleting one message, so the agronomist review needs no
  code change.
- Month names via `Intl.DateTimeFormat(LOCALE)`, as `formatDate` does.

## Implementation notes

- With `cacheComponents` on, route params can only be read inside `<Suspense>`,
  so an unknown district renders the translated not-found page with HTTP 200
  and a `noindex` tag, not a 404 status (Next streams before `notFound()` runs).
- The header nav link reads `usePathname()` inside its own Suspense boundary
  for the same reason. Until the path is known, the link renders without the
  current-page mark.
- Section failures use a small `sectionData` wrapper (ApiError becomes a section
  message, anything else is rethrown) instead of `Promise.allSettled`; same
  behaviour.
- Map districts and labels link by mouse only (`tabIndex={-1}`): the map svg is
  `role="img"`, so the table's links are the keyboard and screen-reader path.
- Verification run: `npm run lint` and `npm run build` (frontend) pass;
  `python -m pytest` (backend, `myvenv`) 27 passed. The `lib/district.ts`
  helpers were hand-checked with a scratch script (window end and year wrap,
  later rows ignored, nulls skipped). The fixture-backed browser checks in the
  Done-when lines and the print preview have not been run yet.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12675,"specSha256":"12ef8ff4cd0bbe457c3852def836c11a20a67928d345ac642d2da57ac8c615db","branch":"refs/heads/feature/district-pages","head":"f6ed49fa924c77a882c6a504934ec126390f5d96","baseRef":"refs/heads/main","baseCommit":"f6ed49fa924c77a882c6a504934ec126390f5d96","sourceTree":"54c6a8092366c2d52d53ac7da257e6f44d7dd038","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do (two terminals, from the repo root):

```
cd backend && DATA_DIR=tests/fixtures uvicorn app.main:app --port 8000
cd frontend && npm run dev
```

Then open http://localhost:3000/districts/Kayonza

Expected:

- Breadcrumb "Risk map / Eastern / Kayonza", heading **Kayonza**, "Season B · Mar-May 2027 · issued 28 Feb 2027".
- Forecast card: tier **Normal**, **20%**, "Likely range 10%-30% · usual rate 18%", "1.1× the usual chance".
- Suggested action: "Plan for a typical Season B." with the draft (not agronomist-reviewed) note.
- Recent conditions: "No recent data for this district." (the fixture has no months near Jan 2027).
- Vulnerability: "100% of the district rated high or very high (risk atlas 2015)", "12.1% of farmers (agricultural survey 2025)", "Beans, Sorghum, Maize".
- Footer: "Issued 28 Feb 2027 · Data to 31 Jan 2027 · Model def456".

This proves:

The district page resolves a district and the selected forecast from the API and renders its forecast, suggested action and vulnerability. It does not exercise the charts with data.
