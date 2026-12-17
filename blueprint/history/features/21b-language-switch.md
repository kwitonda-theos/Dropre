# Feature: Language switch

**From build-plan:** feature 21b
**Build attempt:** 1
**Branch:** feature/language-switch
**Status:** verified

## Goal

Every screen, including the district brief, works in Kinyarwanda under a `/rw/`
path prefix. English stays at the current unprefixed URLs. A visible
English/Kinyarwanda switch in the site header opens the same page and forecast in
the other language. The Kinyarwanda text is Claude's draft. A native speaker
reviews it in 21c.

## In scope

- **Locales:** `en` (default, no prefix) and `rw` (prefix `/rw`). URL shapes:
  - `/` and `/rw`
  - `/districts/{name}` and `/rw/districts/{name}`
  - `/districts/{name}/brief` and `/rw/districts/{name}/brief`
  - `/track-record` and `/rw/track-record`

  `season` and `issued` query parameters work as they do today. `/en/...` is not
  a public URL: it gives a 404 and creates no duplicate pages.
- **Messages:** add `frontend/src/messages/rw.json`, a full draft translation of
  every key in `en.json`. TypeScript must check that it has the same shape
  (a missing or extra key fails the build). It covers navigation, dashboard,
  map, legend, table, selector, tiers, seasons (`Igihembwe A/B`), season
  months, district page, forecast card, conditions, vulnerability, crops,
  suggested actions, track record, footer, notice, not-found, the brief and
  page metadata.
- **Province names:** these come from the backend in English (`Eastern`,
  `Northern`, `Southern`, `Western`, `Kigali City`). Add a `provinces` map to
  both message files, used in the district breadcrumb, with the raw backend
  value as fallback. District names stay as they are (proper nouns).
- **Formatting per locale:** `formatDate`, `formatMonth`, `formatNumber`,
  `formatPercent` and `formatSignedPercent` use the page locale through `Intl`.
  - English output stays exactly as today ("28 Feb 2027", "44%", "13.6%").
  - Kinyarwanda uses Node's `rw` locale data, for example "28 Gashyantare 2027"
    and a comma decimal ("13,6%").
  - All formatting runs on the server. The client components (`NavLink`,
    `PrintButton`, the new switch) do not format numbers or dates.
- **Every screen in both languages:**
  - `<html lang>` is set to the page locale.
  - Page metadata (title and description) is in the page language.
  - Every internal link, the forecast selector form `action`, map and table
    district links, breadcrumbs, "back" links, the brief link and the nav links
    stay in the current language.
- **Language switch** in the site header, hidden in print:
  - It shows a link to the other language with its name in that language
    ("Kinyarwanda" on English pages, "English" on Kinyarwanda pages), with
    `lang` and `hrefLang` set.
  - It keeps the current path and query string, so the same district, brief and
    forecast open.
  - It is a small client component, because the current path and query are
    known only in the browser.
  - When its Suspense fallback shows (before the path is known), it links to the
    other language's home page.
- **States:** loading, service error, empty, not found and section errors keep
  their current behaviour in both languages, with their text in the page
  language.
  - The `not-found` page shows in the page language for `notFound()` calls and
    for unknown paths under either prefix.
  - Unknown paths still give a 404 status.
- **Draft status:** a short `frontend/src/messages/README.md` records that
  `rw.json` is an unreviewed draft by Claude, awaiting native-speaker review
  (21c), including the season names. It is not shown on screen (decided: no
  draft banner).

## Out of scope

- The native-speaker review and corrections (21c).
- Detecting the language from the browser, cookies, or a remembered choice.
  The URL alone decides the language.
- `hreflang` alternates in metadata, sitemaps and SEO work.
- Translating data from the backend other than provinces and crops: district
  names, model version strings, numbers.
- Changing the agronomist-review status of the suggested actions. Their
  "draft guidance" note is translated as it is.
- A frontend unit test runner.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review at
the end of the feature (not after each step). `workflow.checkpointCommits` is
`disabled`, so there are no checkpoint commits between steps. `/complete` creates
the final feature commit.

## Build steps

- [x] **1. Locale-aware i18n API (English only).** In `frontend/src/lib/i18n.ts`:
  - add `type Locale = "en" | "rw"`, `LOCALES`, `isLocale`, `getMessages(locale)`
    and `localePath(locale, path)` (`"/rw" + path` for rw, `path` for en;
    `"/"` becomes `"/rw"`);
  - give every formatter a `locale` argument and route it through `Intl`.

  Thread `locale` (or the `Messages` already passed) through every page and
  component that now calls `getMessages()` at module level or uses a formatter.
  Replace module-level `const t = getMessages()` with per-render lookups.
  Until step 3, `getMessages("rw")` returns English.
  **Done when:** `npm run lint` and `npm run build` pass. English pages render
  the same text, dates and numbers as before (`/`, a district, its brief,
  `/track-record`).

- [x] **2. Locale route trees and locale-aware links.** (Revised during
  `/implement`: a `[lang]` segment above `[district]` would force the district
  and brief pages to await `params` before their translated loading fallback
  under `cacheComponents`. The URL contract is unchanged.)
  - English routes move to `frontend/src/app/(en)/` (a route group, no URL
    segment). Kinyarwanda routes are `frontend/src/app/rw/`. Each tree has its
    own root layout, which sets `<html lang>` and metadata.
  - The route files are thin and pass a fixed `locale` to shared screens in
    `frontend/src/screens/`. No rewrites are needed, and `/en/...` is unmatched,
    so it gives a 404.
  - Catch-alls `(en)/[...rest]` and `rw/[...rest]` call `notFound()`, so
    unknown paths render the localized not-found page.
  - Make `districtHref`, `briefHref`, the nav links, the brand link, home-page
    links, breadcrumbs and the selector `action` take the locale.
  - `NavLink`'s current-page match must work with the `/rw` prefix.

  **Done when:** lint and build pass. The English URLs work exactly as before.
  `/rw`, `/rw/districts/Kayonza`, `/rw/districts/Kayonza/brief` and
  `/rw/track-record` render (still in English text) with `<html lang="rw">`, and
  every link on them stays under `/rw`. `/en/track-record`, `/rw/nowhere` and
  `/nowhere` give 404.

- [x] **3. Draft Kinyarwanda messages.**
  - Write `rw.json` covering every key, plus the `provinces` map in both files.
  - Type `rw` as `Messages` so a missing key fails the build.
  - Use the provinces map in the breadcrumb.
  - Add `messages/README.md` with the draft status.
  - Keep `{placeholder}` names identical to English.

  **Done when:** lint and build pass. A small script (run once, not added to
  the repo) shows that `rw.json` and `en.json` have identical key paths and
  identical `{placeholder}` sets per key. `/rw` pages show Kinyarwanda text,
  dates and numbers.

- [x] **4. Language switch.** Add `frontend/src/components/layout/LanguageSwitch.tsx`
  (`"use client"`) to the header. It works out the other-language URL from
  `usePathname()` and `useSearchParams()`, with a Suspense fallback that links
  to the other language's home page.
  **Done when:** lint and build pass. On `/districts/Kayonza?season=…&issued=…`,
  the switch goes to `/rw/districts/Kayonza?season=…&issued=…` and back. On a
  brief, it opens the other-language brief. The switch is hidden in print.

- [x] **5. Repair review findings F-03, F-04, F-05.**
  - F-03: `formatPercent` turns -0 into 0, so "-0.0%" never shows.
  - F-04: `en satisfies typeof rw` sits beside `rw satisfies typeof en`, so an
    extra key also fails the build.
  - F-05: `Locale`, `localePath` and a new `appPath` move to
    `frontend/src/lib/locale.ts`, which has no message imports. `i18n.ts`
    re-exports them, and `LanguageSwitch` reuses them.

  **Done when:** lint and build pass. -0.0004 formats as "0.0%" (en) and
  "0,0%" (rw), and other English values are unchanged. A temporary extra key in
  `rw.json` fails `tsc` (key removed afterwards).

## Files / areas

- `frontend/src/lib/i18n.ts` - locale type, messages per locale, locale-aware formatters, `localePath`.
- `frontend/src/messages/en.json` - add `provinces`.
- `frontend/src/messages/rw.json` - new draft translation.
- `frontend/src/messages/README.md` - draft status note.
- `frontend/src/app/(en)/` and `frontend/src/app/rw/` - thin route files
  (`layout`, `page`, `not-found`, `track-record`, `districts/[district]`,
  `districts/[district]/brief`, `[...rest]`). `favicon.ico` and `globals.css`
  stay in `app/`.
- `frontend/src/screens/` - shared page bodies taken from today's route files.
- `frontend/src/lib/forecast.ts` - `districtHref` and `briefHref` take the locale.
- `frontend/src/components/**` - take `locale` and `t` instead of module-level messages.
- `frontend/src/components/layout/NavLink.tsx` - prefix-aware current match.
- `frontend/src/components/layout/LanguageSwitch.tsx` - new.

## Data / contracts

- No backend or API changes.
- Locale comes only from the URL: the `rw/` route tree is Kinyarwanda and the
  `(en)` group is English. It never comes from a header or cookie.
- `rw.json` has exactly the key structure of `en.json` and the same
  `{placeholder}` names per message. `format()` leaves an unknown placeholder
  as it is, so a renamed placeholder would show a raw `{name}` on screen.
- Backend values (district names, crop codes, province names) render as React
  text only. Crop and province lookups fall back to the raw value.

## Testing

- The frontend has no unit test runner (see AGENTS.md); do not add one.
- Gates for each step: `cd frontend && npm run lint` and `npm run build`.
- The key/placeholder parity check in step 3 is a one-off script run during
  `/implement`. Report its output.
- Live checks for each step's Done when need the backend and frontend running
  (`docker compose up --build`). `/implement` does not start servers: ask the
  user, or report the checks as not run.

## Notes for the AI

- Lint passed on `main` at `d782bd5` (from the 21a completion). The build also
  passed there.
- Next 16 with `cacheComponents` and `partialPrefetching`. Pages already wrap
  request-time work in `Suspense`. The locale is a literal per route tree, never
  a param. Check the build output for prerender errors after the move.
- Node's ICU has `rw` locale data. This was checked when the spec was written:
  `Intl.DateTimeFormat('rw')` gives "28 Gashyantare 2027" and
  `Intl.NumberFormat('rw')` gives "1.234,5". English output must not change:
  `formatDate` keeps using `en-GB`.
- Write the Kinyarwanda in plain, short sentences for district planners. Keep
  technical terms (SPI, ERA5-Land, CHIRPS) as they are, and keep tier names
  recognisable. The reviewer will correct wording in 21c. Never leave an
  English string in `rw.json` without a translation attempt.
- The overview's UI/UX line says Kinyarwanda ships after native-speaker review.
  The user decided on 17 Dec 2026 to show the switch now without a banner, so the
  overview line needs updating with `/overview` (see the handoff).
- Implementation verified with `npm run lint` and `npm run build` (both pass;
  the build lists the English and `/rw` route trees). The rw/en key and
  placeholder parity script reported 204 keys each, with no missing keys, extra
  keys or placeholder mismatches. `NavLink` needed no change: its hrefs now
  carry the `/rw` prefix, so the exact match against `usePathname()` already
  works. Live checks were not run: no backend or frontend was running.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":11835,"specSha256":"8a96e883de33c99c7fbab3bedf721c8516d8f8de97a299a23a908e7e136c8b62","branch":"refs/heads/feature/language-switch","head":"949e15dd6f7b46207324364be602d029cc43d8ab","baseRef":"refs/heads/main","baseCommit":"d782bd5ac8b4396ff8af1735a4f7d8247c85909e","sourceTree":"eb2cdf9b8ac29d76496e72119c83c92b40e26baa","landing":"local-merge","absentOptional":[]} -->

## Findings

### 21b/F-03 [P2] closed - formatPercent shows a negative zero ("-0.0%") where English showed "0.0%"

**File:** frontend/src/lib/i18n.ts:58
**Found:** 2026-12-17 by /audit (scope: current; lens: quality, security, performance, tests; independent review)
**Why it matters:** The spec requires English output to stay exactly as today. The old formatter used `toFixed`, which prints `-0` as "0". The new one passes the rounded value to `Intl.NumberFormat`, which keeps the sign of negative zero. Checked with Node 24.22 (ICU 78.3): a value of -0.0004 at one digit now gives "-0.0%" (before: "0.0%"), and in Kinyarwanda "-0,0%". This is reachable on the track-record page, where `formatSignedPercent(result.brier_skill_score, ...)` (frontend/src/components/track-record/ResultsTable.tsx:71) shows a Brier skill score that can be slightly negative. Narrow and low impact, but it is a confirmed change to English output.
**Suggested fix:** Normalize negative zero before formatting, for example `const rounded = Math.round(value * 100 * factor) / factor || 0;` (or `signDisplay: "negative"`). Nothing is deleted and no current requirement is lost.
**Resolution:** Fixed 2026-12-17 (repair step 5): `formatPercent` now uses `... / factor || 0`. -0.0004 gives "0.0%" (en) and "0,0%" (rw); other English values are unchanged.
Closed 2026-12-17 by independent review (target 949e15d): `frontend/src/lib/i18n.ts:46` reads `Math.round(value * 100 * factor) / factor || 0` (precedence is `(... / factor) || 0`). The target's `i18n.ts` and `locale.ts`, transpiled to a scratch folder and run on Node 24.22, give "0.0%" (en) and "0,0%" (rw) for -0.0004. For every value from -2.0 to 2.0 in steps of 0.0001, at 0 and 1 digits, `formatPercent(v, "en")` and `formatSignedPercent(v, "en")` matched the base commit's `toFixed` implementation exactly (0 differences). The `|| 0` also maps NaN to 0, but the backend cannot send NaN in JSON. No new defect.

### 21b/F-04 [P2] closed - The rw.json type check does not reject extra keys

**File:** frontend/src/lib/i18n.ts:15
**Found:** 2026-12-17 by /audit (scope: current; lens: quality, security, performance, tests; independent review)
**Why it matters:** The spec's In scope says TypeScript must check that `rw.json` has the same shape as `en.json`, so that "a missing or extra key fails the build". `rw satisfies typeof en` catches only missing keys: excess-property checks apply to object literals, not to an imported JSON module. A scratch check with the project's own `tsc` confirmed that a JSON file with extra keys (top-level and nested) passes, while one missing a nested key fails. Today the files match (a one-off parity script found 204 keys each, no missing or extra keys, and identical placeholder sets), so this is a missing guard, not a current defect. `messages/README.md` correctly describes only the missing-key check.
**Suggested fix:** Add a reverse check so an extra key also fails, for example a type-level assertion that `typeof en` is assignable from `typeof rw` with exact keys (a small recursive `Exact` helper, or `en satisfies typeof rw` alongside the existing check, which catches keys present in rw but absent in en). Alternatively, if extra keys are judged harmless, record that decision in the spec. No current requirement is lost.
**Resolution:** Fixed 2026-12-17 (repair step 5): `en satisfies typeof rw` added beside `rw satisfies typeof en` in `frontend/src/lib/i18n.ts`. A temporary extra `nav.extraKey` in rw.json failed `tsc` with TS1360 (key removed afterwards).
Closed 2026-12-17 by independent review (target 949e15d): `frontend/src/lib/i18n.ts:13-15` has both `en satisfies typeof rw` and `rw satisfies typeof en`. The same pattern, compiled by the project's own `tsc` (strict, resolveJsonModule, bundler resolution, as in `frontend/tsconfig.json`) against scratch copies of the JSON files, passed with the real `rw.json`, failed with TS1360 for an extra nested key (`nav.extraKey`), failed with TS1360 for an extra top-level key, and failed with TS1360/TS2322 for a missing key. `messages/README.md` now describes both checks correctly. No new defect.

### 21b/F-05 [P3] closed - LanguageSwitch redeclares the locale type and the /rw prefix rule

**File:** frontend/src/components/layout/LanguageSwitch.tsx:7
**Found:** 2026-12-17 by /audit (scope: current; lens: quality, security, performance, tests; independent review)
**Why it matters:** The client switch declares its own `type Locale = "en" | "rw"` and reimplements the prefix logic in `otherLanguagePath` (line 13), while `frontend/src/lib/i18n.ts` already exports `Locale` and `localePath`. The behaviour is correct today, but the two copies can drift if a locale or the prefix rule changes. A type-only import (`import type { Locale } from "@/lib/i18n"`) is erased at build time and does not pull the message files into the client bundle.
**Suggested fix:** Import `Locale` with `import type`, and build the English-to-Kinyarwanda direction with `localePath`. Keep the prefix-stripping direction local or move it beside `localePath` as a pure helper without the messages import. No current requirement is lost.
**Resolution:** Fixed 2026-12-17 (repair step 5): `Locale`, `localePath` and a new `appPath` live in `frontend/src/lib/locale.ts`, which has no message imports. `LanguageSwitch` imports them, and `i18n.ts` re-exports them.
Closed 2026-12-17 by independent review (target 949e15d): `frontend/src/components/layout/LanguageSwitch.tsx:6` imports `appPath`, `localePath` and `type Locale` from `@/lib/locale`. It no longer has its own locale type or prefix logic. `frontend/src/lib/locale.ts` has no imports. After `npm run build`, no message text (for example "Urupapuro ntirwabonetse", "Sweet potato", "seasonMonths") appears in `.next/static`, so the client bundle still excludes the message files. Switch paths checked with the target code: `/` -> `/rw`, `/?season=..&issued=..` -> `/rw?season=..&issued=..`, `/rw` -> `/`, `/rw/districts/Kayonza/brief?season=a` -> `/districts/Kayonza/brief?season=a`, and `/rwanda` -> `/rw/rwanda` (no false prefix match). No new defect.

## Independent review

**Status:** passed
**Target commit:** 949e15dd6f7b46207324364be602d029cc43d8ab
**Base commit:** d782bd5ac8b4396ff8af1735a4f7d8247c85909e
**Base ref:** refs/heads/main
**Spec hash:** 8a96e883de33c99c7fbab3bedf721c8516d8f8de97a299a23a908e7e136c8b62
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-17T13:49:17Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-17T13:52:18Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `d782bd5ac8b4396ff8af1735a4f7d8247c85909e..949e15dd6f7b46207324364be602d029cc43d8ab` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD` / `git merge-base refs/heads/main <target>` / `sha256sum blueprint/context/current-feature.md` / `git status --porcelain --untracked-files=all`: pass (HEAD = target, merge base = base, spec hash matches, only review.md and findings.md dirty)
- `cd frontend && npm run lint`: pass
- `cd frontend && npm run build`: pass (Next 16.5.1, TypeScript clean, 13/13 static pages; `/`, `/rw`, both `[...rest]` catch-alls, district, brief and track-record routes in both trees)
- One-off scratch script (outside the repo) for rw/en key and placeholder parity: pass (204 keys each, no missing or extra keys, no placeholder mismatches, array lengths equal)
- Scratch `tsc` run of the `satisfies` pattern on the same tsconfig settings: pass (real files compile; extra nested key, extra top-level key and missing key all fail)
- Scratch run of the target `i18n.ts` and `locale.ts` (transpiled) on Node 24.22: pass (English percent output identical to the base across -2.0..2.0; rw dates and decimals as specified; switch paths correct)
- Backend and pipeline `python -m pytest`: not run (the delta touches no backend or pipeline file)

### Evidence

- Delta: 45 files, all in `frontend/` plus `blueprint/build-plan.md` and the spec. No backend, pipeline, data, CI or compose changes.
- Spec In scope and Done when items checked: the URL shapes come from the `(en)` and `rw` route trees in the build route table. `/en/...` and unknown paths fall to `[...rest]` -> `notFound()` -> each tree's localized `not-found.tsx`. `<html lang={locale}>` and localized metadata are in `screens/RootLayout.tsx`. Every internal link, the selector `action`, map and table links, breadcrumbs, back links, the brief link and the nav links go through `localePath`, `districtHref` or `briefHref` (grep finds no unprefixed literal `href="/"` or `action="/"` left). The provinces map has a raw-value fallback (`DistrictScreen.tsx:128`). The switch has `lang`, `hrefLang`, a Suspense fallback to the other home page, and sits in the header, which is hidden in print.
- Formatting: `formatDate` keeps `en-GB` for English. In Kinyarwanda, "28 Gashyantare 2027", "13,6%" and "1.234,5" render as the spec states. All formatting is in server components. The client components (`NavLink`, `PrintButton`, `LanguageSwitch`) do not format numbers or dates.
- Step 5 repairs re-examined against the code: F-03, F-04 and F-05 are closed with the evidence recorded in the ledger.
- Client bundle: after the build, no message-file text is in `.next/static`. The only "Kinyarwanda" string there is the switch's language name.
- Security: locale comes only from the route tree, never from a header or cookie. Backend values render as React text. The switch builds a protocol-relative `//host` href only if `usePathname()` holds a doubled slash. Next 16.5.1 answers such request paths with a 308 to the normalized path (`resolve-routes.js:107`, `base-server.js:594`), so that input cannot reach the page.
- Performance: `getMessages` returns prebuilt objects. The new per-call `Intl.NumberFormat` in `formatPercent` runs server-side over at most a few hundred values per page, which is negligible (not profiled).
- Tests: the frontend has no test runner, and the spec forbids adding one. No skipped, focused or placeholder tests were added in the delta.

### Findings

- F-03 [P2] closed (repair confirmed)
- F-04 [P2] closed (repair confirmed)
- F-05 [P3] closed (repair confirmed)
- F-06 [P3] open: `formatSignedPercent` drops the "+" for positive values under 1% (`frontend/src/lib/i18n.ts:58`). This predates the feature and is not a blocker.
- F-02 [P2] unverified: carried forward unchanged from earlier work, and not part of this delta.
- No P0 or P1 finding is open or fixed.

### Remaining risk

- Live checks were not run: no backend or frontend server was started, per the review boundary. Not observed at runtime: 404 status codes, `<html lang="rw">` in served HTML, switch round-trips with `season` and `issued` (path logic was checked in isolation), print hiding, and the rendered Kinyarwanda pages.
- `rw.json` is an unreviewed draft. Wording, season names and the kept technical term "Logistic regression" wait for native-speaker review (21c).
- Frontend unit tests are unavailable: no runner is configured, which is intentional per the spec.
- Backend and pipeline pytest were not run, because they are unaffected by this delta.

## Try it now

Run or do:

Start the stack with `docker compose up --build`. Open http://localhost:3000/districts/Kayonza, then click **Kinyarwanda** at the top right of the header.

Expected:

The address becomes `/rw/districts/Kayonza` (keeping any `?season=…&issued=…`). The page shows the same district and forecast with Kinyarwanda text ("Amahirwe y'amapfa muri iki gihembwe", "Subira ku ikarita"), dates like "28 Gashyantare 2027", and the breadcrumb province "Iburasirazuba". The switch now reads **English** and goes back to `/districts/Kayonza`.

This proves:

The `/rw` route tree, the Kinyarwanda messages and formatting, and the switch that keeps the current page and forecast.
