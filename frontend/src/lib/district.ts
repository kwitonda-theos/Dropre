// Pure rules for a district page's recent-conditions charts.
import type { ClimateMonth } from "@/types/district";

/** Months of recent conditions shown on the district page and summed up in the brief. */
export const RECENT_MONTHS = 6;

export type ClimateField = "rain_mm" | "soil_m3_l1";

export interface WindowMonth {
  year: number;
  month: number; // 1-12
  row: ClimateMonth | undefined; // undefined: a gap in the data
}

/**
 * The `count` calendar months ending at the month of `dataAsOf` (YYYY-MM-DD),
 * oldest first. Later rows are ignored; missing months are kept as gaps.
 */
export function recentWindow(rows: ClimateMonth[], dataAsOf: string, count: number): WindowMonth[] {
  const byMonth = new Map(rows.map((row) => [row.year * 12 + row.month - 1, row]));
  const end = Number(dataAsOf.slice(0, 4)) * 12 + Number(dataAsOf.slice(5, 7)) - 1;
  const months: WindowMonth[] = [];
  for (let index = end - count + 1; index <= end; index++) {
    months.push({ year: Math.floor(index / 12), month: (index % 12) + 1, row: byMonth.get(index) });
  }
  return months;
}

/** Mean of `field` per calendar month (1-12) over all rows, skipping nulls. */
export function monthlyUsual(rows: ClimateMonth[], field: ClimateField): Map<number, number> {
  const sums = new Map<number, { total: number; count: number }>();
  for (const row of rows) {
    const value = row[field];
    if (value === null) continue;
    const sum = sums.get(row.month) ?? { total: 0, count: 0 };
    sum.total += value;
    sum.count += 1;
    sums.set(row.month, sum);
  }
  return new Map([...sums].map(([month, { total, count }]) => [month, total / count]));
}

export interface ChartPoint {
  year: number;
  month: number;
  value: number | null;
  usual: number | null;
}

/** A window's values of `field` beside their usual amounts. */
export function chartPoints(window: WindowMonth[], field: ClimateField, usual: Map<number, number>): ChartPoint[] {
  return window.map(({ year, month, row }) => ({
    year,
    month,
    value: row?.[field] ?? null,
    usual: usual.get(month) ?? null,
  }));
}

/** The newest point with a value, if any. */
export function latestPoint(points: ChartPoint[]): ChartPoint | undefined {
  return points.findLast((point) => point.value !== null);
}

export interface RecentConditions {
  rain: ChartPoint[]; // mm per month beside the usual amount
  soil: ChartPoint[]; // top-layer soil moisture as a share of the usual (1 = usual)
  latestRain: ChartPoint | undefined;
  latestSoil: ChartPoint | undefined;
}

/** The `count` months of rainfall and soil moisture ending at `dataAsOf`, and their newest values. */
export function recentConditions(rows: ClimateMonth[], dataAsOf: string, count: number): RecentConditions {
  const window = recentWindow(rows, dataAsOf, count);
  const rain = chartPoints(window, "rain_mm", monthlyUsual(rows, "rain_mm"));
  const soil = chartPoints(window, "soil_m3_l1", monthlyUsual(rows, "soil_m3_l1")).map(
    (point): ChartPoint => ({
      ...point,
      value: point.value !== null && point.usual ? point.value / point.usual : null,
      usual: 1,
    }),
  );
  return { rain, soil, latestRain: latestPoint(rain), latestSoil: latestPoint(soil) };
}
