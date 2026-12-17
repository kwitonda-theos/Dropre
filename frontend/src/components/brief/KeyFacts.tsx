import { RECENT_MONTHS, recentConditions } from "@/lib/district";
import { cropName } from "@/components/district/VulnerabilityCard";
import { format, formatMonth, formatNumber, formatPercent, type Messages } from "@/lib/i18n";
import type { ClimateMonth, Vulnerability } from "@/types/district";
import type { Season } from "@/types/forecast";
import type { ReactNode } from "react";

/**
 * Recent conditions and structural vulnerability as label-value rows.
 * `climate` and `vulnerability` are undefined when their request failed.
 */
export function KeyFacts({
  climate,
  vulnerability,
  dataAsOf,
  season,
  t,
}: {
  climate: ClimateMonth[] | undefined;
  vulnerability: Vulnerability[] | undefined;
  dataAsOf: string;
  season: Season;
  t: Messages;
}) {
  return (
    <section aria-labelledby="facts-heading">
      <h2 id="facts-heading" className="mb-2 border-b border-border pb-1 text-sm font-semibold uppercase tracking-wide text-muted">
        {t.brief.factsHeading}
      </h2>
      <table className="w-full border-collapse text-sm">
        <tbody>
          <ConditionRows climate={climate} dataAsOf={dataAsOf} t={t} />
          <VulnerabilityRows vulnerability={vulnerability} season={season} t={t} />
        </tbody>
      </table>
    </section>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <tr className="border-b border-border">
      <th scope="row" className="py-1 pr-3 text-left align-top font-normal text-muted">
        {label}
      </th>
      <td className="py-1 text-right tabular-nums">{children}</td>
    </tr>
  );
}

function Message({ children }: { children: string }) {
  return (
    <tr className="border-b border-border">
      <td colSpan={2} className="py-1">
        {children}
      </td>
    </tr>
  );
}

function ConditionRows({ climate, dataAsOf, t }: { climate: ClimateMonth[] | undefined; dataAsOf: string; t: Messages }) {
  const { brief: b, conditions: c, locale } = t;
  if (!climate) return <Message>{c.error}</Message>;
  const { latestRain, latestSoil } = recentConditions(climate, dataAsOf, RECENT_MONTHS);
  if (!latestRain && !latestSoil) return <Message>{c.noData}</Message>;
  return (
    <>
      {latestRain && (
        <Row label={format(b.rainFact, { month: formatMonth(latestRain.year, latestRain.month, locale, true) })}>
          {format(latestRain.usual === null ? b.rainValueNoUsual : b.rainValue, {
            value: formatNumber(latestRain.value!, locale, 0),
            usual: formatNumber(latestRain.usual ?? 0, locale, 0),
          })}
        </Row>
      )}
      {latestSoil && (
        <Row label={format(b.soilFact, { month: formatMonth(latestSoil.year, latestSoil.month, locale, true) })}>
          {format(b.soilValue, { percent: formatPercent(latestSoil.value!, locale) })}
        </Row>
      )}
    </>
  );
}

function VulnerabilityRows({
  vulnerability,
  season,
  t,
}: {
  vulnerability: Vulnerability[] | undefined;
  season: Season;
  t: Messages;
}) {
  const v = t.vulnerability;
  if (!vulnerability) return <Message>{v.error}</Message>;
  const row = vulnerability.find((r) => r.season === season);
  if (!row) return <Message>{v.noData}</Message>;
  return (
    <>
      <Row label={v.susceptibility}>
        {row.drought_susceptibility_share === null
          ? v.notPublished
          : format(v.susceptibilityValue, {
              percent: formatPercent(row.drought_susceptibility_share, t.locale),
              year: row.atlas_year,
            })}
      </Row>
      <Row label={v.irrigation}>
        {format(v.irrigationValue, {
          percent: formatPercent(row.irrigating_farmers_share, t.locale, 1),
          year: row.irrigation_sas_year,
        })}
      </Row>
      <Row label={format(v.crops, { season })}>{row.main_crops.map((crop) => cropName(crop, t)).join(", ")}</Row>
    </>
  );
}
