import { TIER_STYLES } from "@/components/dashboard/display";
import { format, formatNumber, formatSignedPercent, type Messages } from "@/lib/i18n";
import { FORECAST_MODEL, type TrackTable } from "@/lib/trackRecord";

const COUNTS = ["hits", "misses", "false_alarms", "correct_negatives"] as const;

/** One season's hits, misses and false alarms for the forecast model and the baselines. */
export function ResultsTable({ table, t }: { table: TrackTable; t: Messages }) {
  const tr = t.trackRecord;
  const id = `track-${table.target}-${table.season}`;
  const forecast = table.rows[0].result;

  return (
    <section
      aria-labelledby={id}
      className="rounded border border-border bg-surface p-5 shadow-card break-inside-avoid"
    >
      <div className="mb-1 flex flex-wrap items-center gap-3">
        <h3 id={id} className="text-sm font-semibold uppercase tracking-wide text-muted">
          {tr.seasons[table.season]}
        </h3>
        {!table.hasSkill && (
          <span
            className={`rounded-full px-2 py-px text-xs uppercase tracking-wide ${TIER_STYLES.noSkill.swatch}`}
          >
            {t.tiers.noSkill}
          </span>
        )}
      </div>
      {table.n !== undefined && table.nEvents !== undefined && (
        <p className="text-sm text-muted">
          {format(tr.tested, { n: formatNumber(table.n, t.locale, 0), events: formatNumber(table.nEvents, t.locale, 0) })}
          {forecast && (
            <>
              {" "}
              {format(tr.caught, { hits: formatNumber(forecast.hits, t.locale, 0), events: formatNumber(forecast.n_events, t.locale, 0) })}
            </>
          )}
        </p>
      )}
      {!table.hasSkill && <p className="mt-2 text-sm">{tr.noSkillNote}</p>}
      <div className="mt-3 overflow-x-auto">
        <table aria-labelledby={id} className="w-full border-collapse text-sm">
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="pb-1 pr-2 font-normal">{tr.model}</th>
              <th scope="col" className="pb-1 pl-2 text-right font-normal">{tr.hits}</th>
              <th scope="col" className="pb-1 pl-2 text-right font-normal">{tr.misses}</th>
              <th scope="col" className="pb-1 pl-2 text-right font-normal">{tr.falseAlarms}</th>
              <th scope="col" className="pb-1 pl-2 text-right font-normal">{tr.correctNegatives}</th>
              <th scope="col" className="pb-1 pl-2 text-right font-normal">{tr.skill}</th>
            </tr>
          </thead>
          <tbody>
            {table.rows.map(({ model, result }) => (
              <tr key={model} className="border-t border-border">
                <th
                  scope="row"
                  className={`py-1.5 pr-2 text-left ${model === FORECAST_MODEL ? "font-semibold" : "font-normal"}`}
                >
                  {tr.models[model]}
                </th>
                {result ? (
                  <>
                    {COUNTS.map((key) => (
                      <td key={key} className="py-1.5 pl-2 text-right tabular-nums">
                        {formatNumber(result[key], t.locale, 0)}
                      </td>
                    ))}
                    <td className="py-1.5 pl-2 text-right tabular-nums">
                      {result.brier_skill_score === null ? "—" : formatSignedPercent(result.brier_skill_score, t.locale)}
                    </td>
                  </>
                ) : (
                  <td colSpan={5} className="py-1.5 pl-2 text-right text-muted">
                    <span aria-hidden="true">—</span>
                    <span className="sr-only">{tr.noResult}</span>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
