import { RECENT_MONTHS, recentConditions } from "@/lib/district";
import { format, formatMonth, formatNumber, formatPercent, getMessages } from "@/lib/i18n";
import type { ClimateMonth, Vulnerability } from "@/types/district";
import type { Season } from "@/types/forecast";
import type { ReactNode } from "react";

const t = getMessages();
const b = t.brief;
const c = t.conditions;
const v = t.vulnerability;

function cropName(crop: string): string {
  return crop in t.crops ? t.crops[crop as keyof typeof t.crops] : crop;
}

/**
 * Recent conditions and structural vulnerability as label-value rows.
 * `climate` and `vulnerability` are undefined when their request failed.
 */
export function KeyFacts({
  climate,
  vulnerability,
  dataAsOf,
  season,
}: {
  climate: ClimateMonth[] | undefined;
  vulnerability: Vulnerability[] | undefined;
  dataAsOf: string;
  season: Season;
}) {
  return (
    <section aria-labelledby="facts-heading">
      <h2 id="facts-heading" className="mb-2 border-b border-border pb-1 text-sm font-semibold uppercase tracking-wide text-muted">
        {b.factsHeading}
      </h2>
      <table className="w-full border-collapse text-sm">
        <tbody>
          <ConditionRows climate={climate} dataAsOf={dataAsOf} />
          <VulnerabilityRows vulnerability={vulnerability} season={season} />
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

function ConditionRows({ climate, dataAsOf }: { climate: ClimateMonth[] | undefined; dataAsOf: string }) {
  if (!climate) return <Message>{c.error}</Message>;
  const { latestRain, latestSoil } = recentConditions(climate, dataAsOf, RECENT_MONTHS);
  if (!latestRain && !latestSoil) return <Message>{c.noData}</Message>;
  return (
    <>
      {latestRain && (
        <Row label={format(b.rainFact, { month: formatMonth(latestRain.year, latestRain.month, true) })}>
          {format(latestRain.usual === null ? b.rainValueNoUsual : b.rainValue, {
            value: formatNumber(latestRain.value!, 0),
            usual: formatNumber(latestRain.usual ?? 0, 0),
          })}
        </Row>
      )}
      {latestSoil && (
        <Row label={format(b.soilFact, { month: formatMonth(latestSoil.year, latestSoil.month, true) })}>
          {format(b.soilValue, { percent: formatPercent(latestSoil.value!) })}
        </Row>
      )}
    </>
  );
}

function VulnerabilityRows({ vulnerability, season }: { vulnerability: Vulnerability[] | undefined; season: Season }) {
  if (!vulnerability) return <Message>{v.error}</Message>;
  const row = vulnerability.find((r) => r.season === season);
  if (!row) return <Message>{v.noData}</Message>;
  return (
    <>
      <Row label={v.susceptibility}>
        {row.drought_susceptibility_share === null
          ? v.notPublished
          : format(v.susceptibilityValue, {
              percent: formatPercent(row.drought_susceptibility_share),
              year: row.atlas_year,
            })}
      </Row>
      <Row label={v.irrigation}>
        {format(v.irrigationValue, {
          percent: formatPercent(row.irrigating_farmers_share, 1),
          year: row.irrigation_sas_year,
        })}
      </Row>
      <Row label={format(v.crops, { season })}>{row.main_crops.map(cropName).join(", ")}</Row>
    </>
  );
}
