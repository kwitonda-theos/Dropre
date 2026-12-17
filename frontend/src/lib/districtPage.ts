// Loads everything a district page or brief shows, server side.
import { ApiError, getClimate, getForecast, getVulnerability, listDistricts, listForecasts } from "@/lib/api";
import { resolveSelection, single, type Selection } from "@/lib/forecast";
import type { ClimateMonth, District, Vulnerability } from "@/types/district";
import type { Forecast } from "@/types/forecast";

// Enough monthly rows (50 years) to give every month a stable "usual" value.
const CLIMATE_MONTHS = 600;

type SearchParams = Record<string, string | string[] | undefined>;

export type DistrictPageData =
  | { kind: "serviceError"; district?: District }
  | { kind: "unknownDistrict" }
  | { kind: "empty"; district: District }
  | { kind: "notFound"; district: District }
  | {
      kind: "found";
      district: District;
      forecast: Forecast;
      selection: Extract<Selection, { kind: "found" }>;
      climate: ClimateMonth[] | undefined; // undefined: the request failed
      vulnerability: Vulnerability[] | undefined; // undefined: the request failed
    };

/** The district with this name, or undefined when there is none. */
export async function findDistrict(name: string): Promise<District | undefined> {
  const districts = await listDistricts();
  return districts.find((d) => d.name === name);
}

/** The district, its selected forecast and its section data. Unexpected errors are thrown. */
export async function loadDistrictPage(name: string, query: SearchParams): Promise<DistrictPageData> {
  let district: District | undefined;
  let summaries;
  try {
    [district, summaries] = await Promise.all([findDistrict(name), listForecasts()]);
  } catch (error) {
    if (error instanceof ApiError) return { kind: "serviceError" };
    throw error;
  }
  if (!district) return { kind: "unknownDistrict" };

  const selection = resolveSelection(summaries, single(query.season), single(query.issued));
  if (selection.kind !== "found") return { kind: selection.kind, district };

  let forecast: Forecast;
  try {
    forecast = await getForecast(selection.summary);
  } catch (error) {
    if (error instanceof ApiError) return { kind: "serviceError", district };
    throw error;
  }
  // A failed section shows its own message; the forecast still renders.
  const [climate, vulnerability] = await Promise.all([
    sectionData(getClimate(district.name, CLIMATE_MONTHS)),
    sectionData(getVulnerability(district.name)),
  ]);
  return { kind: "found", district, forecast, selection, climate, vulnerability };
}

/** A section's data, or undefined when the backend failed to give it. */
async function sectionData<T>(request: Promise<T>): Promise<T | undefined> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof ApiError) return undefined;
    throw error;
  }
}
