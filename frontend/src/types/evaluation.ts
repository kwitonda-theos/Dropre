// Mirrors backend/app/evaluation.py.
import type { Season, Target } from "@/types/forecast";

export type EvaluationScope = "overall" | "decade" | "district";

export interface EvaluationSplit {
  scheme: string;
  block_years: number;
  folds: number[][];
}

export interface ReliabilityBin {
  bin_low: number;
  bin_high: number;
  count: number;
  mean_forecast: number;
  observed_frequency: number;
}

export interface EvaluationResult {
  model_version: string;
  season: Season;
  target: Target;
  scope: EvaluationScope;
  district: string | null;
  decade: number | null;
  test_years: number[];
  n: number;
  n_events: number;
  brier: number;
  // The pipeline writes null when the reference Brier score is 0.
  brier_skill_score: number | null;
  baseline: string;
  reliability_bins: ReliabilityBin[] | null;
  average_precision: number | null;
  base_rate: number;
  pr_curve: { recall: number; precision: number }[] | null;
  hits: number;
  misses: number;
  false_alarms: number;
  correct_negatives: number;
}

export interface Evaluation {
  split: EvaluationSplit;
  reference_model: string;
  results: EvaluationResult[];
}
