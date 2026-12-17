# Feature: Dashboard map

**From build-plan:** feature 18
**Build attempt:** 1
**Branch:** feature/dashboard-map
**Status:** verified

## Goal

Replace the Next.js scaffold page at `/` with the map-first dashboard: Rwanda's 30
districts drawn from the real boundaries, each coloured **and labelled** by its
risk tier for the selected forecast, with season and issue-date selectors. All
user-facing text lives in an English translation file from the start.

## Design reference

- `prototypes/index.html` - layout: header, title row with selectors, notice,
  map card plus a right-hand side column (legend, district list), footer.
- `prototypes/theme.css` - tokens to port into `frontend/src/app/globals.css`
  `@theme` before any feature UI (step 1).
- Deliberate departure: the prototype's stylised tile grid was a placeholder
  ("Real district boundaries arrive with feature #3"). This feature draws the
  real district polygons as an SVG choropleth instead.

## In scope

- Theme tokens, system fonts, page shell (header with brand, footer) and the
  decision-support notice, replacing the scaffold layout and page.
- `frontend/src/messages/en.json` holding every user-facing string, including
  tier names and season names, plus a small typed loader in `src/lib/i18n.ts`.
- A server-side API client and response types for `GET /forecasts`,
  `GET /forecasts/{year}/{season}/{issue_date}` and `GET /districts/boundaries`.
- Season and issue-date selectors as a plain GET form (works without
  JavaScript), with the selection in the URL.
- SVG choropleth of the 30 districts, each showing district name and tier text
  on the map; no-skill districts shown distinctly with their historical rate.
- Legend card and a "Districts by risk" table covering all 30 districts.
- Loading, empty (no forecast issued), selection-not-found, and service-error
  states.
- Footer with issue date, data-as-of date, model version and the
  decision-support line (project-wide "every screen" rule).
- Clean printing: form controls hidden when printed.
- `API_URL` server-side setting so the frontend container reaches the backend.

## Out of scope

- District pages and links from the map or table to them (#19).
- Track-record page and its nav link (#20).
- Kinyarwanda, a language switcher and locale routing (#21). `en.json` is the
  only messages file; no `[lang]` route segment.
- Severe-drought target on the map (served by the API; shown on district pages
  in #19). The map shows the `moderate` target only.
- Numeric tier thresholds in the legend (they live in `pipeline/tiers.json`,
  which the frontend may not read; the API does not serve them yet).
- In-season issue dates (#23); the selector simply lists whatever the API lists.
- Any backend change. Any new npm dependency (no map library, no i18n library).
- A frontend unit-test runner (see Testing).

## Build loop

`workflow.stepReview` is `feature`: build all steps in order, then stop once for
review of the whole feature. `workflow.checkpointCommits` is `disabled`: no
checkpoint commits between steps. `/complete` creates the final feature commit.

Before writing framework code, read `frontend/AGENTS.md` and the relevant bundled
docs in `frontend/node_modules/next/dist/docs/` (this is Next.js 16 with
`cacheComponents: true`): `searchParams` in pages, `Suspense`/loading with
Cache Components, `"use cache"`, and environment variables.

## Build steps

- [x] **1. Theme, shell and translations.** Port the `:root` tokens from
  `prototypes/theme.css` into `globals.css` (`@theme`, light only; drop the
  scaffold dark-mode block and the Geist fonts in favour of the theme's system
  font stacks). Add `src/messages/en.json` and `src/lib/i18n.ts`
  (`getMessages()` returning the typed dictionary, a `{name}` interpolation
  helper, and the locale constant `en` used for `<html lang>` and date
  formatting). Rewrite `layout.tsx` (metadata title/description from messages,
  header with brand "Dropre" and a single "Risk map" nav item marked
  `aria-current="page"`, footer slot) and replace `page.tsx` with the title and
  the notice "Decision support, not an official warning. Escalations are
  approved by a meteorologist or agronomist before being shared." Delete the
  unused scaffold SVGs in `frontend/public/`.
  **Done when:** `npm run lint` and `npm run build` pass; `npm run dev` shows the
  header, notice and footer in the theme colours; a search of `src/app` and
  `src/components` finds no hard-coded user-facing English outside `en.json`.

- [x] **2. Forecast selection and data states.** Add `src/types/forecast.ts`
  mirroring the backend models (`ForecastSummary`, `ForecastRow`, `Forecast`,
  `Tier`, `Season`) and `src/lib/api.ts` (server-only; base URL from
  `process.env.API_URL`, default `http://localhost:8000`; non-2xx or network
  failure throws a typed error). The page reads `season` (`<year><A|B>`, e.g.
  `2027B`) and `issued` (`YYYY-MM-DD`) from `searchParams` and resolves the
  selection with the rules in Data / contracts. Render the title row, the
  selectors form, the footer metadata, and every non-map state. Data access
  sits inside a `Suspense` boundary with a "Loading forecast..." fallback.
  The map area may show the district table only until step 3.
  **Done when:** with the backend running on a scratch `DATA_DIR` (see Testing):
  `/` shows the newest forecast; choosing another season and pressing "Show"
  updates the URL and title; `?season=1999A` shows the not-found message with a
  link to `/`; an empty forecasts folder shows the no-forecast message; with the
  backend stopped the page shows the service-error message, not a Next error
  page. `npm run lint` and `npm run build` pass **with the backend stopped**.

- [x] **3. District map, legend and table.** Add `src/lib/map.ts` (pure
  functions: GeoJSON `Polygon`/`MultiPolygon` to SVG path strings fitted to a
  fixed `viewBox`, longitude scaled by cos of the mean latitude, latitude
  flipped; points rounded to 0.1 viewBox units with consecutive duplicates
  dropped; a label point per district at the area-weighted centroid of its
  largest ring). Add `src/components/dashboard/DistrictMap.tsx`,
  `TierLegend.tsx` and `DistrictTable.tsx` (server components). Projected paths
  are computed once and cached (`"use cache"` per the bundled docs) since the
  boundaries file does not change between requests. Each district path carries
  a tier class (`fill` from theme tokens via Tailwind classes, no inline
  styles), a `<title>` with name, tier and percentage, and an on-map text label
  of name and tier. The SVG has `role="img"` and an accessible name; the table
  is the full text alternative. Hovering a label enlarges it (more for small
  districts) with a halo in its tier colour, so Kigali's labels can be read
  (added at user request during review).
  **Done when:** a browser screenshot of `/` against the scratch data shows all
  30 districts with legible name and tier labels (Kigali's three small districts
  included; shrink their label font if needed), no-skill districts hatched/grey
  with "No skill" and the historical rate, and missing rows as "No data"; the
  served HTML for `/` is under 300 KB uncompressed (`curl -s localhost:3000 |
  wc -c`); print preview hides the form; `npm run lint` and `npm run build`
  pass with the backend stopped.

- [x] **4. Container wiring.** In `docker-compose.yml` give the frontend service
  `environment: API_URL: http://backend:8000`; document `API_URL` in
  `.env.example` next to the existing entries. Leave the `NEXT_PUBLIC_API_URL`
  build arg as it is.
  **Done when:** `docker compose up --build` serves `/` on :3000 showing the
  no-forecast message from the real (empty) `data/forecasts/`, not the
  service-error message.

## Files / areas

- `frontend/src/app/globals.css`, `layout.tsx`, `page.tsx` (rewrite)
- `frontend/src/messages/en.json` (new)
- `frontend/src/lib/i18n.ts`, `api.ts`, `map.ts` (new)
- `frontend/src/types/forecast.ts` (new)
- `frontend/src/components/dashboard/` - `DistrictMap.tsx`, `TierLegend.tsx`,
  `DistrictTable.tsx`, `ForecastSelector.tsx` (new)
- `frontend/public/` - remove `file.svg`, `globe.svg`, `next.svg`,
  `vercel.svg`, `window.svg`
- `docker-compose.yml`, `.env.example`
- Read-only references: `backend/app/forecasts.py`, `backend/app/districts.py`,
  `prototypes/index.html`, `prototypes/theme.css`

## Data / contracts

**Backend (unchanged, consumed as-is):**

- `GET /forecasts` -> `ForecastSummary[]` (`year`, `season` `A|B`, `issue_date`,
  `model_version`, `data_as_of`, `created_at`), newest issue date first; `[]`
  when nothing is issued.
- `GET /forecasts/{year}/{season}/{issue_date}` -> summary fields plus `rows[]`
  (`district`, `target` `moderate|severe`, `probability`, `prob_low`,
  `prob_high`, `historical_rate`, `has_skill`, `tier`
  `Normal|Watch|Alert|Warning`); 404 when absent, 500 when unreadable.
- `GET /districts/boundaries` -> geoBoundaries GeoJSON; district name in
  `properties.shapeName`, joined to `rows[].district` by exact name (the join
  was verified in #3). Real file is ~6 MB, hence the simplification in step 3.

**URL:** `/?season=<YYYY><A|B>&issued=<YYYY-MM-DD>`, both optional.

- No `season`: newest summary (first in the list).
- `season` matching a listed (year, season): that season, with `issued` if it
  matches one of its issue dates, otherwise its newest issue date (this is what
  happens when the user changes only the season and presses Show).
- `season` present but malformed or not listed: not-found state.

**Season options:** distinct (year, season) from the list, newest first, label
"Season A · Sep-Dec {year}" / "Season B · Mar-May {year}" (months plus calendar
year, so the label is unambiguous whatever agricultural-year naming a reader
uses). **Issue-date options:** that season's issue dates, newest first,
formatted like "28 Feb 2027" via `Intl.DateTimeFormat` with the `en` locale.

**Per-district display (moderate target only):**

- `has_skill` true: tier fill and label; percentage = `probability`.
- `has_skill` false: no-skill style (grey with hatching), label "No skill",
  percentage = `historical_rate` marked as historical ("hist. 16%"). The
  `tier` value is not shown for these rows.
- No moderate row for a boundary district: "No data" style.
- Percentages rounded to whole numbers.
- Table order: Warning, Alert, Watch, Normal, No skill, No data; then
  displayed percentage descending; then name.

**States (all text from `en.json`):** loading ("Loading forecast..."), no
forecast issued, selected forecast not found (with link to `/`), forecast
service unavailable (any network error, non-2xx, or boundaries failure; ask the
user to try again in a minute, since the hosted backend sleeps when idle).
District names come from our own API and render as React text (escaped), never
as HTML.

**Footer (when a forecast is shown):** "Issued {date}", "Data to {data_as_of}",
"Model {model_version}", "Decision support, not an official warning." With no
forecast only the last line shows.

## Testing

- The frontend has no unit-test runner, so no frontend unit tests are added in
  this feature. Evidence is `npm run lint`, `npm run build` (with the backend
  stopped), and dev-server screenshots of each state. `src/lib/map.ts` is pure
  logic that would merit Vitest tests once `/tests` adds a runner.
- No backend code changes; `python -m pytest` in `backend/` should stay green.
- Scratch data for evidence (never committed, kept in the session scratchpad):
  a folder with `boundaries/` holding a copy of the real
  `data/boundaries/geoBoundaries-RWA-ADM2.geojson` and `forecasts/` holding
  hand-made `forecast_<YYYY><S>_<date>.csv` files in the backend's column
  format covering all 30 districts, with a mix of tiers, some `has_skill`
  false, one district missing, and at least two seasons. Start the backend
  with `DATA_DIR` pointing at it.
- No Browser tests command exists; do not add one.

## Notes for the AI

- Server components throughout; the selector is a GET `<form>` with a "Show"
  submit button, so no `'use client'` is needed. Keep it that way unless the
  bundled docs force otherwise.
- The map colours the `moderate` target because the prototype and overview
  frame the headline as "chance of a rainfall drought (SPI <= -1)".
- The legend explains tiers in words ("compared with each district's usual
  drought rate") without numbers; thresholds are provisional and live in
  `pipeline/tiers.json`.
- Tier colours always appear with the tier name (overview UI/UX rule). Use the
  theme's `--tier-*` and `--tier-*-ink` pairs for fill and label colour.
- Data access must not run at build time: the Docker image builds with no
  backend available.
- Do not name Meteo Rwanda as the approver; the institutional partner is not
  yet known (overview Users section).
- Keep `frontend/AGENTS.md` as `next dev` writes it.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13138,"specSha256":"847aed662994fd0c95c0e530e28ea75e12462585f9331dc3d2f89bf87a7c3935","branch":"refs/heads/feature/dashboard-map","head":"7158e49f37b17b59cfb535c35b2c7dfe95bec6c9","baseRef":"refs/heads/main","baseCommit":"7158e49f37b17b59cfb535c35b2c7dfe95bec6c9","sourceTree":"681fe4ef705b572bdd2f243520bc24d8cb65499b","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

Stop the Docker stack. In one terminal, from `backend/`, run `$env:DATA_DIR = "C:\Users\kwito\AppData\Local\Temp\claude\s\771698787632\scratchpad\data"; uvicorn app.main:app --port 8000`. In another, from `frontend/`, run `npm run dev`. Open http://localhost:3000, hover over the "Nyarugenge" label, then pick "Season A · Sep-Dec 2026" and press **Show**.

Expected:

The heading reads "Drought risk by district - Season B · Mar-May 2027". All 30 districts are coloured and labelled; Ngororero and the other districts show "No skill" with "hist. 16%". The Nyarugenge label grows to about twice its size while the pointer is on it. After **Show**, the URL contains `?season=2026A&issued=2027-02-28`, and the heading changes to Season A · Sep-Dec 2026 with issue date 31 Aug 2026. Nyamasheke shows "No data".

This proves:

The map reads the chosen season from the URL, uses that season's latest issue date when the chosen one doesn't belong to it, shows no-skill and missing districts as the spec describes, and enlarges labels on hover.
