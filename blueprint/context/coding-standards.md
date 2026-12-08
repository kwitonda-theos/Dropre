# Coding Standards

> Conventions for Dropre: Next.js 16 frontend, FastAPI backend and ML service,
> scikit-learn model, Postgres. Commands live in `AGENTS.md`.

## Architecture

- Monorepo: `frontend/` (Next.js), `backend/` (FastAPI gateway), `ml-service/`
  (FastAPI + scikit-learn), Postgres. Wired by `docker-compose.yml`.
- The browser talks only to `backend/` (via `NEXT_PUBLIC_API_URL`). Only
  `backend/` calls `ml-service/` (via `ML_SERVICE_URL`) and the database.
- Keep services independent: no shared Python package between `backend/` and
  `ml-service/`. Duplicate a small schema rather than couple them.
- Config comes from environment variables (`pydantic-settings` in the backend).
  Never commit `.env`; add new keys to `.env.example`.

## Python (backend, ml-service)

- Python 3.12, type hints on all function signatures
- FastAPI app in `app/main.py`; split into `app/<module>.py` files as it grows
- Pydantic models for every request and response body
- Validate inputs at the API boundary (Pydantic `Field` constraints, known
  district names) and return proper HTTP status codes via `HTTPException`
- Map downstream failures (ML service, database) to a clear 5xx with a short
  detail message, as `/health/ml` does
- Database access through SQLAlchemy 2.0 in `backend/` only
  > TODO: migrations tool not chosen yet (Alembic is the usual fit); decide when
  > the first table lands.
- Naming: `snake_case` functions and modules, `PascalCase` classes,
  `UPPER_SNAKE_CASE` constants

## ML model

- Training code and data prep stay out of the serving path; the ML service only
  loads a saved artifact from `ml-service/models/`
- Model binaries (`*.joblib`, `*.onnx`) are gitignored; record how to reproduce
  them (data source, script, version) alongside the training code
- Raw data lives in `datasets/` (gitignored)
- Every prediction response carries `model_version`
- Probabilities are always in `[0, 1]`
  > TODO: training code location not decided yet.

## TypeScript / React (frontend)

- Strict mode; no `any` (use proper types or `unknown`)
- Define types for props and for backend API responses in `src/types/`
- Functional components and hooks only
- Server components by default; `'use client'` only for interactivity or
  browser APIs
- This is Next.js 16: read `frontend/AGENTS.md` and the bundled docs in
  `frontend/node_modules/next/dist/docs/` before using framework APIs
- Fetch data from the backend API, not directly from the ML service or database

## File Organization (frontend)

- Pages: `src/app/[route]/page.tsx`
- Components: `src/components/[feature]/ComponentName.tsx`
- Types: `src/types/[feature].ts`
- Lib/Utils (including the API client): `src/lib/[utility].ts`
- Components PascalCase, functions camelCase, constants SCREAMING_SNAKE_CASE

## Styling

- Tailwind CSS v4: CSS-first config (`@theme` in `globals.css`), no
  `tailwind.config.js`
- No inline styles
  > TODO: component library and visual direction not chosen yet.

## Error Handling

- Backend: raise `HTTPException` with a specific status; never leak stack traces
- Frontend: show a user-friendly message when the API fails or returns no data

## Testing

The blueprint installs no test runner; testing is opt-in at the project level,
because the overlay can't know your stack. Adding unit testing is an explicit
setup task the AI can do through the normal workflow, either as a build-plan item
or with `/tests`. The setup should choose the stack-native runner, wire the
scripts or commands, add a small example test, and update the Commands section
of `AGENTS.md`.

When `AGENTS.md` declares a `Verify` command, treat it as the umbrella automated
gate. It combines only the checks this project actually has, in this order when
available: typecheck, tests, then build. The command does not enable an absent
test runner or replace focused evidence. It gives local work and optional CI one
exact command to run. `/ci` owns Verify and CI setup. `/tests` adds the real test
command to Verify when it already exists, but never creates CI only because
testing was configured.

**The opt-in switch is one signal: a `test` command in the Commands section of
`AGENTS.md`.** Declare one and **tests become a gate for logic-bearing steps**,
not an optional extra; leave it out and the loop verifies logic with the evidence
it already uses (run it, a screenshot, the build). Adding the runner is itself a
deliberate step, never a silent mid-step install. This is the single definition
of the switch; the skills and `ai-interaction.md` only point back here.

- **What to test (the scope rule):** pure logic where a wrong answer is possible -
  parsers, formatters, validators, id/slug builders, server actions. These have
  assertable inputs and outputs and real edge cases (empty, missing, malformed).
- **What not to test:** UI components and integration-level surfaces (render or
  export routes, anything driving a real browser or external service). Verify those
  with a screenshot and the build, not brittle unit tests.
- **The gate (when a runner is configured):** a build step that adds in-scope logic
  must ship a passing test in the same reviewable diff. The project's test command
  must be green before the step is approved, before any checkpoint commit, and
  before `/complete` merges. UI and integration-only steps are exempt and ride on
  screenshot plus build evidence.
- **When it's named:** the `/feature` spec's Testing section predicts the coverage,
  `/implement` writes the test with the step, and if a step surfaces logic the spec
  didn't foresee, add a focused test then.
- An empty suite should fail, not pass, so "no tests ran" never looks like "passed".
- Python tests live in each service's `tests/` folder (`tests/test_*.py`) and use
  FastAPI's `TestClient`; mock the ML service with `httpx` mocking when testing
  the backend.
- Run them via the project's test command (see Commands in `AGENTS.md`), not a
  hardcoded tool name.

Stack binding: pytest for `backend/` and `ml-service/` (configured). The frontend
has no runner yet; if one is added via `/tests`, prefer Vitest.

## Browser Verification

For UI and integration behavior, prefer real browser evidence over reading the
code and assuming it works.

- Browser automation is separately opt-in through `/tests browser`. That setup
  reuses a compatible runner or prefers Playwright for supported projects, then
  documents the exact command as `Browser tests` in `AGENTS.md`.
- When `Browser tests` is declared, add focused coverage for stable behavioral
  done-whens when it is proportionate, and run the documented command during
  `/check`. Do not assume it proves visual fidelity, real authenticated-profile
  behavior, browser chrome, or another claim the test does not observe.
- If no Browser tests command is declared, do not add a runner silently in the
  middle of an unrelated feature. Use the available dev server, browser
  screenshots, build output, API output, or manual evidence instead.
- Browser tests are not part of the default Verify command or CI unless the user
  separately chooses that slower gate.
- Browser evidence is especially important for flows that click, type, submit,
  navigate, download files, render complex layouts, or depend on client-side
  state.

## Code Quality

- No commented-out code unless specified
- No unused imports or variables
- Keep functions under 50 lines when possible

## Comments

Write code that explains itself; comment only what the code cannot say.
Over-commenting is a common AI tell, so resist it.

- Comment the **why**, not the **what**. Delete any comment that restates the code.
- No banner/header blocks, section dividers, or step-by-step narration of obvious
  code. A file does not need a comment announcing each region.
- A comment earns its place only when it captures something the code can't: a
  non-obvious decision, a gotcha or workaround, why a value is what it is, or a
  link to a spec or issue.
- Prefer self-documenting names and small functions over explanatory comments.
- Keep doc comments minimal: a one-line purpose on an exported type or function is
  plenty; don't write JSDoc that just repeats the signature.
- When in doubt, leave the comment out.

## Writing

- No em dashes (U+2014) in generated content: docs, comments, commit messages,
  READMEs, specs. They read as AI-generated.
- Use a hyphen for `term - description` separators; rephrase prose with commas,
  parentheses, or a colon. Avoid en dashes and the ellipsis character too.
