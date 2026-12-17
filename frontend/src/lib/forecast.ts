// Pure rules for choosing a forecast from the URL and showing each district.
import { localePath, type Locale } from "@/lib/i18n";
import type { ForecastRow, ForecastSummary, Season, Target, Tier } from "@/types/forecast";

export interface SeasonOption {
  key: string; // "2027B", the value of the `season` URL parameter
  year: number;
  season: Season;
}

export type Selection =
  | { kind: "empty" }
  | { kind: "notFound" }
  | {
      kind: "found";
      summary: ForecastSummary;
      seasons: SeasonOption[];
      issueDates: string[];
    };

const SEASON_KEY = /^(\d{4})([AB])$/;

export function seasonKey(summary: { year: number; season: Season }): string {
  return `${summary.year}${summary.season}`;
}

// Season B (Mar-May) of a year comes before its Season A (Sep-Dec).
function seasonOrder(option: { year: number; season: Season }): number {
  return option.year * 2 + (option.season === "A" ? 1 : 0);
}

/** A URL parameter's single value. A repeated parameter becomes "", which matches nothing. */
export function single(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? "" : value;
}

/**
 * Pick the forecast to show.
 * - No `season`: the newest issued forecast.
 * - A listed `season`: its `issued` date when that matches, else its newest.
 * - A malformed or unlisted `season`: not found.
 */
export function resolveSelection(
  summaries: ForecastSummary[],
  season: string | undefined,
  issued: string | undefined,
): Selection {
  if (summaries.length === 0) return { kind: "empty" };

  const newestFirst = [...summaries].sort((a, b) =>
    a.issue_date === b.issue_date
      ? seasonOrder(b) - seasonOrder(a)
      : b.issue_date.localeCompare(a.issue_date),
  );

  let key = seasonKey(newestFirst[0]);
  if (season !== undefined) {
    if (!SEASON_KEY.test(season)) return { kind: "notFound" };
    key = season;
  }
  const inSeason = newestFirst.filter((summary) => seasonKey(summary) === key);
  if (inSeason.length === 0) return { kind: "notFound" };

  const summary = inSeason.find((s) => s.issue_date === issued) ?? inSeason[0];

  const seen = new Map<string, SeasonOption>();
  for (const s of newestFirst) {
    seen.set(seasonKey(s), { key: seasonKey(s), year: s.year, season: s.season });
  }
  const seasons = [...seen.values()].sort((a, b) => seasonOrder(b) - seasonOrder(a));

  return {
    kind: "found",
    summary,
    seasons,
    issueDates: inSeason.map((s) => s.issue_date),
  };
}

export type DisplayKind = Tier | "noSkill" | "noData";

export interface DistrictDisplay {
  name: string;
  kind: DisplayKind;
  value: number | null; // probability, or the historical rate when kind is noSkill
}

/** A row's tier, "noSkill" where the model has no skill, or "noData" without a row. */
export function displayKind(row: ForecastRow | undefined): DisplayKind {
  if (!row) return "noData";
  return row.has_skill ? row.tier : "noSkill";
}

const KIND_ORDER: DisplayKind[] = ["Warning", "Alert", "Watch", "Normal", "noSkill", "noData"];

/**
 * How each district is shown for the moderate-drought target: its tier and
 * probability, or its historical rate where the model has no skill, or no data.
 * Sorted by tier severity, then displayed value (highest first), then name.
 */
export function districtDisplays(names: string[], rows: ForecastRow[]): DistrictDisplay[] {
  const moderate = new Map(
    rows.filter((row) => row.target === "moderate").map((row) => [row.district, row]),
  );
  const allNames = new Set([...names, ...moderate.keys()]);

  const displays = [...allNames].map((name): DistrictDisplay => {
    const row = moderate.get(name);
    const kind = displayKind(row);
    return { name, kind, value: !row ? null : kind === "noSkill" ? row.historical_rate : row.probability };
  });

  return displays.sort(
    (a, b) =>
      KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) ||
      (b.value ?? 0) - (a.value ?? 0) ||
      a.name.localeCompare(b.name),
  );
}

export interface TargetForecast {
  kind: DisplayKind;
  row: ForecastRow | undefined;
}

/** One district's moderate (headline) and severe forecasts. */
export function districtForecast(
  district: string,
  rows: ForecastRow[],
): { moderate: TargetForecast; severe: TargetForecast } {
  const find = (target: Target): TargetForecast => {
    const row = rows.find((r) => r.district === district && r.target === target);
    return { kind: displayKind(row), row };
  };
  return { moderate: find("moderate"), severe: find("severe") };
}

/** A query string that keeps the selected forecast, "" when none is given. */
export function selectionQuery(selection?: { season: string; issued: string }): string {
  return selection ? `?${new URLSearchParams(selection)}` : "";
}

/** Link to a district page in the given language, keeping the selected forecast. */
export function districtHref(locale: Locale, name: string, selection?: { season: string; issued: string }): string {
  return localePath(locale, `/districts/${encodeURIComponent(name)}${selectionQuery(selection)}`);
}

/** Link to a district's printable brief in the given language, keeping the selected forecast. */
export function briefHref(locale: Locale, name: string, selection?: { season: string; issued: string }): string {
  return localePath(locale, `/districts/${encodeURIComponent(name)}/brief${selectionQuery(selection)}`);
}
