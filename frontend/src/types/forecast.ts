// Mirrors backend/app/forecasts.py and the boundaries served by backend/app/districts.py.

export type Season = "A" | "B";
export type Tier = "Normal" | "Watch" | "Alert" | "Warning";
export type Target = "moderate" | "severe";

export interface ForecastSummary {
  year: number;
  season: Season;
  issue_date: string; // YYYY-MM-DD
  model_version: string;
  data_as_of: string; // YYYY-MM-DD
  created_at: string;
}

export interface ForecastRow {
  district: string;
  target: Target;
  probability: number;
  prob_low: number;
  prob_high: number;
  historical_rate: number;
  has_skill: boolean;
  tier: Tier;
}

export interface Forecast extends ForecastSummary {
  rows: ForecastRow[];
}

export type Position = number[]; // [longitude, latitude]

export type DistrictGeometry =
  | { type: "Polygon"; coordinates: Position[][] }
  | { type: "MultiPolygon"; coordinates: Position[][][] };

export interface BoundaryFeature {
  type: "Feature";
  properties: { shapeName: string };
  geometry: DistrictGeometry;
}

export interface Boundaries {
  type: "FeatureCollection";
  features: BoundaryFeature[];
}
