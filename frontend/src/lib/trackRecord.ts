// Pure rules for the track-record page: which tested models to show and how.
import type { EvaluationResult, EvaluationSplit } from "@/types/evaluation";
import type { Season, Target } from "@/types/forecast";

// The model the forecasts are issued with (pipeline/dropre_pipeline/forecast.py,
// `MODEL = random_forest.MODEL`).
export const FORECAST_MODEL = "random_forest";

// Display order: the forecast model, then the three baselines.
export const TRACK_MODELS = [FORECAST_MODEL, "persistence", "logistic", "historical_rate"] as const;

export type TrackModel = (typeof TRACK_MODELS)[number];

const TARGETS: Target[] = ["moderate", "severe"];
const SEASONS: Season[] = ["A", "B"];

export interface TrackRow {
  model: TrackModel;
  result: EvaluationResult | undefined;
}

export interface TrackTable {
  target: Target;
  season: Season;
  rows: TrackRow[];
  n: number | undefined; // district-seasons tested
  nEvents: number | undefined; // of which droughts
  // Same rule as pipeline tiers.has_skill: the forecast model's overall Brier
  // skill score is above 0. A missing result or null score counts as no skill.
  hasSkill: boolean;
}

/** One table per target (moderate first) and season (A first) from the overall results. */
export function trackTables(results: EvaluationResult[]): TrackTable[] {
  const overall = results.filter((r) => r.scope === "overall");
  return TARGETS.flatMap((target) =>
    SEASONS.map((season): TrackTable => {
      const rows = TRACK_MODELS.map((model) => ({
        model,
        result: overall.find((r) => r.model_version === model && r.season === season && r.target === target),
      }));
      const first = rows.find((row) => row.result)?.result;
      const skill = rows[0].result?.brier_skill_score;
      return {
        target,
        season,
        rows,
        n: first?.n,
        nEvents: first?.n_events,
        hasSkill: skill !== undefined && skill !== null && skill > 0,
      };
    }),
  );
}

/** True when at least one tracked model has an overall result. */
export function hasTrackRecord(tables: TrackTable[]): boolean {
  return tables.some((table) => table.rows.some((row) => row.result));
}

/** First and last tested year across the folds, or undefined without folds. */
export function testedYears(split: EvaluationSplit): { first: number; last: number } | undefined {
  const years = split.folds.flat();
  if (years.length === 0) return undefined;
  return { first: Math.min(...years), last: Math.max(...years) };
}
