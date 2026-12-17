// Mirrors backend/app/districts.py.
import type { Season } from "@/types/forecast";

export interface District {
  name: string;
  province: string;
}

export interface Vulnerability {
  season: Season;
  very_high_pct: number | null;
  high_pct: number | null;
  moderate_pct: number | null;
  low_pct: number | null;
  very_low_pct: number | null;
  drought_susceptibility_share: number | null; // high + very high, 0-1
  irrigating_farmers_share: number; // 0-1
  irrigation_sas_year: number;
  main_crops: string[];
  atlas_year: number;
}

export interface ClimateMonth {
  year: number;
  month: number;
  rain_mm: number | null;
  temp_c: number | null;
  rh_pct: number | null;
  vpd_kpa: number | null;
  soil_m3_l1: number | null;
  soil_m3_l2: number | null;
}
