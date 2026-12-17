import { chartPoints, latestPoint, monthlyUsual, recentWindow, type ChartPoint } from "@/lib/district";
import { format, formatMonth, formatNumber, formatPercent, getMessages } from "@/lib/i18n";
import type { ClimateMonth } from "@/types/district";
import type { ReactNode } from "react";
import { Card } from "./Card";

const t = getMessages();
const c = t.conditions;

const MONTHS_SHOWN = 6;
// Chart frame in viewBox units: plot area between the padding and the month labels.
const W = 240;
const H = 120;
const LEFT = 8;
const RIGHT = 232;
const TOP = 8;
const BOTTOM = 100;

/** `rows` is undefined when the climate request failed. */
export function ConditionsCard({ rows, dataAsOf }: { rows: ClimateMonth[] | undefined; dataAsOf: string }) {
  if (!rows) {
    return (
      <Card id="conditions-heading" heading={c.heading}>
        <p role="status">{c.error}</p>
      </Card>
    );
  }

  const window = recentWindow(rows, dataAsOf, MONTHS_SHOWN);
  const rain = chartPoints(window, "rain_mm", monthlyUsual(rows, "rain_mm"));
  // Soil moisture as a share of the usual for each month (1 = usual).
  const soil = chartPoints(window, "soil_m3_l1", monthlyUsual(rows, "soil_m3_l1")).map(
    (point): ChartPoint => ({
      ...point,
      value: point.value !== null && point.usual ? point.value / point.usual : null,
      usual: 1,
    }),
  );
  const latestRain = latestPoint(rain);
  const latestSoil = latestPoint(soil);

  return (
    <Card id="conditions-heading" heading={c.heading}>
      {!latestRain && !latestSoil ? (
        <p>{c.noData}</p>
      ) : (
        <div className="grid gap-6 sm:grid-cols-2">
          <Chart
            title={c.rainTitle}
            unit={c.rainUnit}
            summary={
              latestRain
                ? format(latestRain.usual === null ? c.rainSummaryNoUsual : c.rainSummary, {
                    month: formatMonth(latestRain.year, latestRain.month, true),
                    value: formatNumber(latestRain.value!, 0),
                    usual: formatNumber(latestRain.usual ?? 0, 0),
                  })
                : c.noData
            }
          >
            <RainBars points={rain} />
          </Chart>
          <Chart
            title={c.soilTitle}
            unit={c.soilUnit}
            summary={
              latestSoil
                ? format(c.soilSummary, {
                    month: formatMonth(latestSoil.year, latestSoil.month, true),
                    percent: formatPercent(latestSoil.value!),
                  })
                : c.noData
            }
          >
            <SoilLine points={soil} />
          </Chart>
        </div>
      )}
    </Card>
  );
}

function Chart({ title, unit, summary, children }: { title: string; unit: string; summary: string; children: ReactNode }) {
  return (
    <figure className="m-0">
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="mb-2 text-xs text-muted">{unit}</p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}. ${summary}`} className="block h-auto w-full rounded-sm bg-surface-sunk">
        {children}
      </svg>
      <div aria-hidden="true" className="mt-1 flex gap-3 text-xs text-muted">
        <span><i className="mr-1 inline-block h-[3px] w-3 bg-accent align-middle" />{c.observed}</span>
        <span><i className="mr-1 inline-block h-[3px] w-3 bg-faint align-middle" />{c.usual}</span>
      </div>
      <figcaption className="mt-1 text-sm">{summary}</figcaption>
    </figure>
  );
}

const slot = (count: number) => (RIGHT - LEFT) / count;
const centre = (index: number, count: number) => LEFT + slot(count) * (index + 0.5);

function MonthLabels({ points }: { points: ChartPoint[] }) {
  return (
    <g className="fill-faint" fontSize={9} textAnchor="middle">
      {points.map((point, index) => (
        <text key={index} x={centre(index, points.length)} y={H - 6}>
          {formatMonth(point.year, point.month)}
        </text>
      ))}
    </g>
  );
}

function RainBars({ points }: { points: ChartPoint[] }) {
  const max = Math.max(1, ...points.flatMap((p) => [p.value ?? 0, p.usual ?? 0])) * 1.1;
  const y = (value: number) => BOTTOM - (value / max) * (BOTTOM - TOP);
  const width = slot(points.length) * 0.6;
  const usual = points
    .map((p, i) => (p.usual === null ? null : `${centre(i, points.length)},${y(p.usual)}`))
    .filter(Boolean)
    .join(" ");
  return (
    <>
      {points.map((point, index) =>
        point.value === null ? null : (
          <rect
            key={index}
            x={centre(index, points.length) - width / 2}
            y={y(point.value)}
            width={width}
            height={BOTTOM - y(point.value)}
            className="fill-accent"
          />
        ),
      )}
      <polyline points={usual} fill="none" strokeWidth={2} strokeDasharray="4 3" className="stroke-faint" />
      <MonthLabels points={points} />
    </>
  );
}

function SoilLine({ points }: { points: ChartPoint[] }) {
  const values = points.flatMap((p) => (p.value === null ? [] : [p.value]));
  const low = Math.min(0.5, ...values) - 0.05;
  const high = Math.max(1.5, ...values) + 0.05;
  const y = (value: number) => BOTTOM - ((value - low) / (high - low)) * (BOTTOM - TOP);

  // A gap in the data breaks the line.
  const segments: string[][] = [[]];
  points.forEach((point, index) => {
    if (point.value === null) segments.push([]);
    else segments[segments.length - 1].push(`${centre(index, points.length)},${y(point.value)}`);
  });

  return (
    <>
      <line x1={0} x2={W} y1={y(1)} y2={y(1)} strokeWidth={2} strokeDasharray="4 3" className="stroke-faint" />
      <text x={RIGHT} y={y(1) - 3} fontSize={9} textAnchor="end" className="fill-faint">
        100%
      </text>
      {segments.map((segment, index) =>
        segment.length > 1 ? (
          <polyline key={index} points={segment.join(" ")} fill="none" strokeWidth={2.5} className="stroke-accent" />
        ) : null,
      )}
      {points.map((point, index) =>
        point.value === null ? null : (
          <circle key={index} cx={centre(index, points.length)} cy={y(point.value)} r={2.5} className="fill-accent" />
        ),
      )}
      <MonthLabels points={points} />
    </>
  );
}
