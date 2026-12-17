# Feature: District brief

**From build-plan:** feature 21a
**Build attempt:** 1
**Branch:** feature/district-brief
**Status:** verified

## Goal

Give planners a one-page, printable drought brief for each district and forecast,
in English, that they can print or save as PDF from the browser and pass on. It
sums up the district page on one A4 sheet and carries the data dates, the model
version, the disclaimer and a sign-off line.

## Design reference

- `prototypes/brief.html` is the layout to follow: an A4 sheet with a header
  (district, brief title with season, Dropre with the issue date), a disclaimer
  bar, a headline (tier box with the percentage, plus a summary sentence), two
  columns (Suggested action | Key facts), "How to read this", and a footer
  (data date, model, approval line). The screen-only toolbar holds the print button.
- Colours, type and spacing come from the theme already ported to
  `frontend/src/app/globals.css`. Do not add a second copy of `theme.css`.
- Differences from the prototype, because the API does not provide this data
  (see Out of scope): no Season A SPI row, no vegetation row, no past drought
  seasons, no "5 of 9 cases" track-record line, no data-source list. There is no
  language toggle either; that comes in 21b.

## In scope

- New route `/districts/[district]/brief`, taking the same `season` and `issued`
  query parameters as the district page and choosing the forecast with the
  same `resolveSelection` rules.
- Brief content, using only data the frontend already fetches:
  - Header: district name, "District drought brief" with the season name
    (`t.seasons`) and its months (`t.seasonMonths`), "Dropre", and the issue date.
  - Disclaimer: the existing notice text ("Decision support, not an official
    warning." plus the approval sentence).
  - Headline for the moderate target. When it has skill: a tier box with the
    probability and tier name, then a sentence giving the probability, the
    ratio to the usual rate (only when `historical_rate > 0`), the usual rate,
    and the likely range. When it has no skill: a hatched "No skill" box with
    the historical rate, plus the existing no-skill explanation. When there is
    no row: the existing "no forecast for this district" text. After the
    headline, the severe-drought line in the same form as on the district page.
  - Suggested action: the same fixed per-season, per-tier text as `ActionCard`,
    plus its "draft, not reviewed by an agronomist" note. With no data, show
    `t.action.noData`.
  - Key facts table: latest month's rainfall against its usual value, latest
    soil moisture as a share of its usual value (same calculation as
    `ConditionsCard`), drought susceptibility, irrigating farmers, and main
    crops for the season (same values and "not published" handling as
    `VulnerabilityCard`). When the climate or vulnerability request fails,
    its rows show that section's existing error text and the rest of the
    brief still renders. When there is no data, the rows show the existing
    no-data text.
  - How to read this: a short fixed text that defines drought (SPI ≤ -1 over the
    season, severe ≤ -1.5), says the tiers Normal, Watch, Alert and Warning
    compare this season's chance with the district's usual chance (lowest to
    highest), and explains that "No skill" means the historical rate is shown.
    No numeric thresholds (they are provisional and kept in the pipeline settings).
  - Footer: issued date, data-to date, model version, and an "Approved for
    sharing by: ____" line.
- Screen-only toolbar (hidden when printing): a "Print / save as PDF" button
  (`window.print()`) and a link back to the district page that keeps the selection.
- Print styling: the brief fits one A4 portrait page with the browser's default
  margins. The site header, toolbar and on-screen shadows are hidden in print.
  Tier colours print (`print-color-adjust: exact` on the tier box).
- A "District brief" link on the district page (hidden when printing), next to
  "Back to map", that carries the selected `season` and `issued`.
- Page title: "{name} district brief - Dropre".
- All new text goes in `frontend/src/messages/en.json`, under a new `brief`
  section, reusing existing keys where the wording is the same.
- Error and empty states, sharing the frame (`Shell`) and messages with the
  district page:
  - loading (Suspense fallback)
  - service error (`ApiError` on districts, list or forecast)
  - unknown district (`notFound()`)
  - no forecast issued
  - forecast not found, with a link to the latest brief for the district

## Out of scope

- Kinyarwanda text, a language switch, and `/rw/` routes (21b), plus the
  native-speaker review (21c). Do not add an `rw.json` or a locale parameter.
- A generated PDF file or any PDF library (decided: the browser's print dialog).
- New backend endpoints or data: SPI history, vegetation/NDVI, past drought
  seasons, track-record figures, data-source metadata.
- Charts on the brief. It uses numbers only, to stay light and print cleanly.
- Changes to how other pages print. The only exception is hiding the site
  header in print, which applies to every page.
- A frontend unit test runner.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review at
the end of the feature (not after each step). `workflow.checkpointCommits` is
`disabled`, so there are no checkpoint commits between steps. `/complete` creates
the final feature commit.

## Build steps

- [x] **1. Shared district forecast loading.** Move the data loading that
  `frontend/src/app/districts/[district]/page.tsx` does inline (`findDistrict`,
  list and resolve the selection, fetch the forecast, `sectionData` for climate
  and vulnerability) into a server-only helper in
  `frontend/src/lib/districtPage.ts`. It returns a discriminated result:
  `serviceError | empty | notFound | found{district, forecast, selection, climate, vulnerability}`.
  Unknown districts still call `notFound()` in the page. The district page uses
  the helper and renders exactly as before.
  **Done when:** `npm run lint` and `npm run build` pass, and the district page
  shows the same output and the same states as before: a valid district, an
  unknown district (404), a bad `season`, and the backend stopped (service error).

- [x] **2. Key-facts values as pure functions.** Pull the "latest rain vs usual"
  and "latest soil moisture % of usual" calculation out of `ConditionsCard` into
  `frontend/src/lib/district.ts`, so `ConditionsCard` and the brief share it.
  `ConditionsCard` output does not change.
  **Done when:** lint and build pass, and the district page's Recent conditions
  summaries show the same values as before for the same district.

- [x] **3. Brief route and content.** Add
  `frontend/src/app/districts/[district]/brief/page.tsx`, plus brief components
  under `frontend/src/components/brief/` (the header, headline, key facts, and a
  `"use client"` `PrintButton`). Add the `brief` messages to `en.json`. Cover
  every state listed in In scope, the three headline variants (skill, no skill,
  no data), the section error and no-data rows, and the metadata title.
  **Done when:** lint and build pass. With the backend running, the brief for a
  district matches the district page's numbers, tier, action and vulnerability
  for the same `season`/`issued`. A no-skill district (Season B) shows the
  historical rate and explanation. An unknown district gives a 404, and a bad
  `season` shows "not found" with a link to the latest brief.

- [x] **4. Print layout and entry link.** Apply A4 print styling (toolbar and
  site header `print:hidden`, no shadows, tier colours kept), and add the
  "District brief" link on the district page with the selection query.
  **Done when:** lint and build pass. The district page link opens the brief for
  the same forecast. The browser's print preview of the brief (Chrome or Edge,
  A4, default margins) shows exactly one page, with no site header or toolbar,
  and the tier colour visible.

## Files / areas

- `frontend/src/app/districts/[district]/page.tsx` - use the shared loader; add the brief link.
- `frontend/src/app/districts/[district]/brief/page.tsx` - new route.
- `frontend/src/lib/districtPage.ts` - new server-side loader (uses `lib/api.ts` and `lib/forecast.ts`).
- `frontend/src/lib/district.ts` - shared latest-conditions helper.
- `frontend/src/components/district/ConditionsCard.tsx` - use the shared helper.
- `frontend/src/components/brief/*` - new brief components, including the client `PrintButton`.
- `frontend/src/app/layout.tsx` - `print:hidden` on the site header.
- `frontend/src/messages/en.json` - new `brief` section.
- Read only: `prototypes/brief.html`, `frontend/src/app/globals.css`, `components/district/*`.

## Data / contracts

- No backend or API changes. The brief reads `GET /districts`,
  `GET /forecasts`, the selected forecast, `getClimate(name, 600)` and
  `getVulnerability(name)` through the existing `lib/api.ts`.
- URL: `/districts/{encodeURIComponent(name)}/brief?season=YYYYA|B&issued=YYYY-MM-DD`.
  Both parameters are optional, follow the same rules as the district page, and
  are built with `selectionQuery`. Feature 21b will put the same path under
  `/rw`, so do not put language in the query string.
- District names and crop names come from the backend. Render them as React
  text only (no `dangerouslySetInnerHTML`).

## Testing

- The frontend has no unit test runner (see AGENTS.md); do not add one in this feature.
- Gates for each step: `cd frontend && npm run lint` and `npm run build`.
- Manual checks, with the backend running from `docker compose up --build` or
  uvicorn: the states listed in each step's Done when, and one print preview
  from step 4. Report only the checks that were actually run.
- Backend and pipeline are not changed, so their pytest suites are not needed.
  Run them only if a step touches them.

## Notes for the AI

- Lint passed on `main` when this spec was written (`npm run lint`, no output).
  `npm run build` was not run.
- Keep the brief as a server component. Only `PrintButton` needs `"use client"`.
- Get every string through `getMessages()`/`format`. 21b will replace
  `getMessages()` with a locale-aware version, so do not hardcode English in
  JSX and do not import `en.json` directly.
- Reuse `TIER_STYLES`, `districtForecast`, `formatPercent`, `formatNumber`,
  `formatMonth` and `formatDate`. Do not copy the forecast-card wording; reuse
  `forecastCard.*` keys where the brief uses the same sentence.
- Do not add a global `@page` rule, because it would change how every page
  prints. If A4 sizing needs one, put it only in the brief route.
- The "How to read" text and the "Approved for sharing by" line are fixed
  English copy. Keep them short.
- Implementation verified with `npm run lint` and `npm run build` (both pass).
  The live and print-preview checks in the steps' Done when were not run: no
  backend or frontend was running, and this skill does not start servers.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":11082,"specSha256":"4f82f8d3e59c7c4976ffc51fa42a6a6f3587ff3b53e94a3adf1387769f36cdda","branch":"refs/heads/feature/district-brief","head":"24c605207af0e8eedd0584ac4ef08d2456c18e4e","baseRef":"refs/heads/main","baseCommit":"24c605207af0e8eedd0584ac4ef08d2456c18e4e","sourceTree":"58e66fa6f13c9fc53887604482b2e8f9bd9b3b14","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

Start the stack with `docker compose up --build`. Open http://localhost:3000, pick any district, click **District brief**, then press **Print / save as PDF**.

Expected:

The brief shows the same probability, tier, suggested action and vulnerability figures as the district page for that forecast. The print preview (A4, default margins) is one page, with no site header or toolbar and the tier colour visible.

This proves:

The brief is reachable from the district page, matches the selected forecast, and prints as a single page.
