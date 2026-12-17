// Client for the Dropre backend. Server code only: it reads the API_URL setting,
// which in Docker points at the backend container (http://backend:8000).
import { projectBoundaries, type DistrictMapData } from "@/lib/map";
import type { ClimateMonth, District, Vulnerability } from "@/types/district";
import type { Evaluation } from "@/types/evaluation";
import type { Boundaries, Forecast, ForecastSummary } from "@/types/forecast";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

/** The backend could not be reached or answered with an error status. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    options?: ErrorOptions,
  ) {
    super(message, options);
    this.name = "ApiError";
  }
}

async function getJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`);
  } catch (cause) {
    throw new ApiError(`Request to ${path} failed`, undefined, { cause });
  }
  if (!response.ok) {
    throw new ApiError(`Request to ${path} returned ${response.status}`, response.status);
  }
  try {
    return (await response.json()) as T;
  } catch (cause) {
    throw new ApiError(`Response from ${path} is not JSON`, response.status, { cause });
  }
}

export function listForecasts(): Promise<ForecastSummary[]> {
  return getJson("/forecasts");
}

export function getForecast(summary: ForecastSummary): Promise<Forecast> {
  return getJson(`/forecasts/${summary.year}/${summary.season}/${summary.issue_date}`);
}

export function listDistricts(): Promise<District[]> {
  return getJson("/districts");
}

export function getVulnerability(district: string): Promise<Vulnerability[]> {
  return getJson(`/districts/${encodeURIComponent(district)}/vulnerability`);
}

export function getClimate(district: string, months: number): Promise<ClimateMonth[]> {
  return getJson(`/districts/${encodeURIComponent(district)}/climate?months=${months}`);
}

/** Cross-validated results for every model, season and target, all districts together. */
export function getEvaluation(): Promise<Evaluation> {
  return getJson("/evaluation?scope=overall");
}

export function getBoundaries(): Promise<Boundaries> {
  return getJson("/districts/boundaries");
}

// The boundaries never change while the server runs, and projecting the ~6 MB
// file takes a few hundred milliseconds, so the result is kept in memory.
// A failed load is forgotten so the next request tries again.
let districtMap: Promise<DistrictMapData> | undefined;

export function getDistrictMap(): Promise<DistrictMapData> {
  districtMap ??= getBoundaries()
    .then(projectBoundaries)
    .catch((error: unknown) => {
      districtMap = undefined;
      throw error;
    });
  return districtMap;
}
