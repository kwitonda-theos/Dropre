import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { Footer } from "@/components/layout/Footer";
import { Notice } from "@/components/layout/Notice";
import { Shell } from "@/components/layout/Shell";
import { ResultsTable } from "@/components/track-record/ResultsTable";
import { ApiError, getEvaluation } from "@/lib/api";
import { format, getMessages, type Locale, type Messages } from "@/lib/i18n";
import { hasTrackRecord, testedYears, trackTables } from "@/lib/trackRecord";
import type { Evaluation } from "@/types/evaluation";
import type { Target } from "@/types/forecast";

export function trackRecordMetadata(locale: Locale): Metadata {
  return { title: getMessages(locale).trackRecord.title };
}

/** Hits, misses and false alarms against the baselines. */
export function TrackRecordScreen({ locale }: { locale: Locale }) {
  const t = getMessages(locale);
  const tr = t.trackRecord;
  return (
    <Suspense fallback={<Shell heading={tr.heading} t={t}>{tr.loading}</Shell>}>
      <TrackRecord t={t} />
    </Suspense>
  );
}

async function TrackRecord({ t }: { t: Messages }) {
  const tr = t.trackRecord;
  // The results come from the backend at request time, never from the build.
  await connection();
  let evaluation: Evaluation;
  try {
    evaluation = await getEvaluation();
  } catch (error) {
    if (error instanceof ApiError) return <Shell heading={tr.heading} t={t}>{tr.serviceError}</Shell>;
    throw error;
  }

  const tables = trackTables(evaluation.results);
  if (!hasTrackRecord(tables)) return <Shell heading={tr.heading} t={t}>{tr.empty}</Shell>;

  const years = testedYears(evaluation.split);
  const targets: Target[] = ["moderate", "severe"];

  return (
    <>
      <main className="mx-auto w-full max-w-content flex-1 p-6">
        <h1 className="text-[1.75rem] font-semibold">{tr.heading}</h1>
        {years && (
          <p className="mb-4 mt-1 max-w-prose text-sm text-muted">
            {format(tr.subtitle, { first: years.first, last: years.last, block: evaluation.split.block_years })}
          </p>
        )}
        <Notice t={t} />
        <section
          aria-labelledby="how-to-read"
          className="mb-6 rounded border border-border bg-surface p-5 shadow-card break-inside-avoid"
        >
          <h2 id="how-to-read" className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">
            {tr.howHeading}
          </h2>
          {/* The call tier mirrors drought_call_tier in pipeline/tiers.json. */}
          <p className="mb-2 text-sm">{tr.howCall}</p>
          <ul className="mb-2 list-disc pl-5 text-sm">
            <li>{tr.howHit}</li>
            <li>{tr.howMiss}</li>
            <li>{tr.howFalseAlarm}</li>
            <li>{tr.howCorrect}</li>
          </ul>
          <p className="mb-2 text-sm">{tr.howSkill}</p>
          <p className="text-sm">{tr.howHistorical}</p>
        </section>
        {targets.map((target) => (
          <section key={target} aria-labelledby={`track-${target}`} className="mb-6">
            <h2 id={`track-${target}`} className="mb-3 text-lg font-semibold">
              {tr.targets[target]}
            </h2>
            <div className="grid items-start gap-4 lg:grid-cols-2">
              {tables
                .filter((table) => table.target === target)
                .map((table) => (
                  <ResultsTable key={table.season} table={table} t={t} />
                ))}
            </div>
          </section>
        ))}
      </main>
      <Footer t={t} />
    </>
  );
}
