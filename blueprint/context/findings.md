# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-02 [P2] unverified - Action major tags v7 could not be confirmed to exist

**File:** .github/workflows/forecast.yml:40
**Found:** 2026-12-16 by /audit (scope: current; lens: quality, security, performance, tests; independent review)
**Why it matters:** The job uses `actions/checkout@v7` and `actions/setup-python@v7`. The spec asks for the current major release tags at implementation time, but this review had no network access to confirm those tags are published. Every other workflow in the local GitHub folder uses `checkout@v4` or older, so there is no local corroboration. If either tag does not exist, every scheduled and dispatched run fails at job setup and no forecast is issued, which is the feature's whole purpose. Unverified: no confirming evidence either way.
**Suggested fix:** Confirm both tags on the actions' GitHub release pages (or by a manual dispatch run on `main`). If either is missing, pin to the latest published major. No current requirement is lost.
**Resolution:**

### F-06 [P3] open - formatSignedPercent drops the "+" for positive values under 1%

**File:** frontend/src/lib/i18n.ts:58
**Found:** 2026-12-17 by /audit (scope: current; lens: quality, security, performance, tests; independent review)
**Why it matters:** The doc comment promises "+2.9%" for a positive change. But `!percent.startsWith("0")` also suppresses the sign for any positive value that rounds below 1%: 0.004 gives "0.4%" and 0.009 gives "0.9%" (en and rw), where "+0.4%" was meant. The guard was intended to stop "+0.0%". It shows only on the track-record Brier skill score (`frontend/src/components/track-record/ResultsTable.tsx:71`), where a small positive skill reads as unsigned. This predates the feature: the base commit has the same logic, and this delta only added the `locale` argument. The spec freezes English output, so fixing it here would change English output. It is a follow-up candidate, not a blocker.
**Suggested fix:** Add the sign when the rounded value is non-zero, not by checking the first character. For example, return `+${percent}` when `Math.round(value * 100 * 10 ** digits) > 0`. This changes the English output for values between 0.05% and 1%, so it needs the user's decision (or a later feature). Nothing is deleted.
**Resolution:**
