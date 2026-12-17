# Feature: Native-speaker review

**From build-plan:** feature 21c
**Build attempt:** 1
**Branch:** feature/native-speaker-review
**Status:** verified

## Goal

Record that a native Kinyarwanda speaker has reviewed `rw.json` and approved it
with no corrections, and remove the "unreviewed draft" markers, so the
Kinyarwanda screens and brief ship as reviewed text.

## In scope

- **Review outcome:** the user reported on 17 Dec 2026 that a native speaker
  checked the whole draft, including the season names, and approved it as it is.
  There are no corrections to apply, so `frontend/src/messages/rw.json` does not
  change.
- **Messages README:** `frontend/src/messages/README.md` no longer calls
  `rw.json` an unreviewed draft by Claude. It says the file was written as a draft
  in 21b and approved by a native-speaker review on 17 Dec 2026 with no
  corrections. It keeps the key/placeholder parity rule. It adds one rule: any new
  or changed Kinyarwanda text is unreviewed until a native speaker checks it.
- **Code comment:** remove the "Draft by Claude, awaiting native-speaker review
  (feature 21c)" comment at `frontend/src/lib/i18n.ts:14`. Behaviour does not
  change.
- **Turn Kinyarwanda on for users:** already done. In 21b the user decided
  (17 Dec 2026) to show the English/Kinyarwanda switch and the `/rw/` routes with
  no draft banner. The repo has no draft gate, banner, `noindex` or feature flag
  to remove. With the review recorded, the overview line "English ships first,
  Kinyarwanda after native-speaker review (incl. season names)" is met as it
  stands, so no overview edit is needed.

## Out of scope

- Any wording change to `rw.json` or `en.json`.
- The agronomist review of the suggested actions. The on-screen
  `action.draft` note ("not yet reviewed by an agronomist") stays in both
  languages.
- SEO additions such as `hreflang` alternates in metadata, a sitemap or
  `robots.txt`. None exist for English either, and no feature asks for them.
- Recording the reviewer's name or other personal details.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review.
`workflow.checkpointCommits` is `disabled`, so no checkpoint commits are offered.
`/complete` creates the final feature commit.

## Build steps

- [x] **1. Mark the translation as reviewed.**
  - Rewrite the `rw.json` entry in `frontend/src/messages/README.md` as described
    in In scope. Keep the parity rule (both `satisfies` checks fail the build on a
    missing or extra key).
  - Delete the draft comment line in `frontend/src/lib/i18n.ts`.
  - Confirm with `grep -rn -i "draft by claude\|unreviewed\|awaiting native" frontend/src`
    that no other draft-status marker remains (the agronomist `action.draft`
    message is expected and stays).
  - **Done when:** the README states the reviewed status and the review date, the
    i18n comment is gone, `rw.json` and `en.json` are byte-for-byte unchanged
    (`git diff --stat` shows neither), and `npm run lint` and `npm run build`
    pass in `frontend/`.

## Files / areas

- `frontend/src/messages/README.md` - review status.
- `frontend/src/lib/i18n.ts` - remove the draft comment (line 14).

## Data / contracts

None. No message keys, routes, API shapes or stored data change.

## Testing

- The frontend has no unit test runner, and nothing here is logic.
- `npm run lint` and `npm run build` in `frontend/`. The build also re-runs the
  rw/en key parity check.
- No Verify command is declared in `AGENTS.md`. No live or visual checks are
  needed, because no rendered text changes.

## Notes for the AI

- The review outcome comes from the user's message ("a reviewer checked and it
  is good"). Do not invent corrections or "improve" the Kinyarwanda.
- Keep the README short and plain. Do not name the reviewer.
- This is the last sub-item of feature 21. `/complete` decides whether the
  parent item 21 can be ticked.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":3928,"specSha256":"5c8f01fae6b3cb28ab56d3473f213123c78aca31c66fc27794c353e738216a14","branch":"refs/heads/feature/native-speaker-review","head":"8f8a780ae715904dcb0640f0b5480aac2af2ac7b","baseRef":"refs/heads/main","baseCommit":"8f8a780ae715904dcb0640f0b5480aac2af2ac7b","sourceTree":"9d29b3cb2e236bd850e2b86ae111cb36d83b6020","landing":"local-merge","absentOptional":[]} -->
