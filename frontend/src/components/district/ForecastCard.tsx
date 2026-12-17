import { TIER_STYLES } from "@/components/dashboard/display";
import { districtForecast, type TargetForecast } from "@/lib/forecast";
import { format, formatNumber, formatPercent, type Messages } from "@/lib/i18n";
import type { Forecast } from "@/types/forecast";
import { Card } from "./Card";

const position = (value: number) => `${Math.min(Math.max(value, 0), 1) * 100}%`;

export function ForecastCard({ district, forecast, t }: { district: string; forecast: Forecast; t: Messages }) {
  const c = t.forecastCard;
  const pct = (value: number) => formatPercent(value, t.locale);
  const { moderate, severe } = districtForecast(district, forecast.rows);
  const { kind, row } = moderate;

  return (
    <Card id="forecast-heading" heading={c.heading}>
      <p className="mb-3 text-sm text-muted">
        {format(c.definition, { months: t.seasonMonths[forecast.season], year: forecast.year })}
      </p>
      <span
        className={`inline-block rounded-sm px-3 py-1 text-sm font-semibold uppercase tracking-wide ${TIER_STYLES[kind].swatch}`}
      >
        {t.tiers[kind]}
      </span>

      {!row && <p className="mt-3">{c.noData}</p>}

      {row && kind === "noSkill" && (
        <>
          <p className="mt-3 mb-1 text-5xl font-bold tabular-nums">{pct(row.historical_rate)}</p>
          <p className="text-sm text-muted">
            {format(c.noSkillRate, { percent: pct(row.historical_rate) })}
          </p>
          <p className="mt-4 rounded bg-surface-sunk px-4 py-3 text-sm">{c.noSkillText}</p>
        </>
      )}

      {row && kind !== "noSkill" && (
        <>
          <p className="mt-3 mb-1 text-5xl font-bold tabular-nums">{pct(row.probability)}</p>
          <p className="text-sm text-muted">
            {format(c.range, {
              low: pct(row.prob_low),
              high: pct(row.prob_high),
              usual: pct(row.historical_rate),
            })}
          </p>
          {/* The numbers above say the same; the scale only pictures them. */}
          <div aria-hidden="true" className="relative mt-5 mb-2 h-3.5 rounded-full bg-surface-sunk">
            <div
              className={`absolute inset-y-0 rounded-full opacity-60 ${TIER_STYLES[kind].swatch}`}
              style={{ left: position(row.prob_low), width: `calc(${position(row.prob_high)} - ${position(row.prob_low)})` }}
            />
            <div
              className="absolute -top-1 h-[22px] w-0.5 -translate-x-1/2 bg-muted"
              style={{ left: position(row.historical_rate) }}
            />
            <div
              className="absolute -top-1 h-[22px] w-1 -translate-x-1/2 rounded-sm bg-text"
              style={{ left: position(row.probability) }}
            />
          </div>
          <div aria-hidden="true" className="flex justify-between text-xs text-faint">
            <span>{c.scaleStart}</span>
            <span>{format(c.scaleUsual, { percent: pct(row.historical_rate) })}</span>
            <span>{c.scaleEnd}</span>
          </div>
          {row.historical_rate > 0 && (
            <p className="mt-4 inline-block rounded bg-surface-sunk px-3 py-2 text-sm">
              <b className="block text-lg tabular-nums">
                {format(c.ratio, { ratio: formatNumber(row.probability / row.historical_rate, t.locale) })}
              </b>
            </p>
          )}
        </>
      )}

      <SevereLine severe={severe} t={t} />
    </Card>
  );
}

function SevereLine({ severe, t }: { severe: TargetForecast; t: Messages }) {
  const line = severeLine(severe, t);
  return line ? <p className="mt-4 border-t border-border pt-3 text-sm">{line}</p> : null;
}

/** "Severe drought (SPI ≤ -1.5): ...", or undefined when there is no severe row. */
export function severeLine({ kind, row }: TargetForecast, t: Messages): string | undefined {
  if (!row) return undefined;
  const c = t.forecastCard;
  const pct = (value: number) => formatPercent(value, t.locale);
  const value =
    kind === "noSkill"
      ? format(c.severeNoSkill, { percent: pct(row.historical_rate) })
      : format(c.severeRange, {
          percent: pct(row.probability),
          low: pct(row.prob_low),
          high: pct(row.prob_high),
        });
  return format(c.severe, { value });
}
