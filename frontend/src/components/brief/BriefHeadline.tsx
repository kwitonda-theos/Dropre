import { TIER_STYLES } from "@/components/dashboard/display";
import { severeLine } from "@/components/district/ForecastCard";
import { districtForecast } from "@/lib/forecast";
import { format, formatNumber, formatPercent, type Messages } from "@/lib/i18n";
import type { Forecast } from "@/types/forecast";

/** The moderate-drought chance in a tier box, the sentence that reads it, and the severe line. */
export function BriefHeadline({ district, forecast, t }: { district: string; forecast: Forecast; t: Messages }) {
  const b = t.brief;
  const c = t.forecastCard;
  const pct = (value: number) => formatPercent(value, t.locale);
  const { moderate, severe } = districtForecast(district, forecast.rows);
  const { kind, row } = moderate;
  const value = !row ? undefined : kind === "noSkill" ? row.historical_rate : row.probability;
  const severeText = severeLine(severe, t);

  return (
    <section className="grid grid-cols-[auto_1fr] items-center gap-5">
      <div className={`min-w-28 rounded px-5 py-3 text-center ${TIER_STYLES[kind].swatch}`}>
        {value !== undefined && <b className="block text-4xl leading-none tabular-nums">{pct(value)}</b>}
        <span className="mt-1 block text-sm font-semibold uppercase tracking-wide">{t.tiers[kind]}</span>
      </div>
      <div className="text-sm">
        {!row && <p>{c.noData}</p>}
        {row && kind === "noSkill" && (
          <>
            <p className="mb-1 text-base">{format(c.noSkillRate, { percent: pct(row.historical_rate) })}</p>
            <p>{c.noSkillText}</p>
          </>
        )}
        {row && kind !== "noSkill" && (
          <p className="text-base">
            <strong>{format(b.headline, { name: district, percent: pct(row.probability) })}</strong>{" "}
            {row.historical_rate > 0
              ? format(b.headlineRatio, {
                  ratio: formatNumber(row.probability / row.historical_rate, t.locale),
                  usual: pct(row.historical_rate),
                })
              : format(b.headlineUsual, { usual: pct(row.historical_rate) })}{" "}
            {format(b.range, { low: pct(row.prob_low), high: pct(row.prob_high) })}
          </p>
        )}
        {severeText && <p className="mt-2 text-muted">{severeText}</p>}
      </div>
    </section>
  );
}
