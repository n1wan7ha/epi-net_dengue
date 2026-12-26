/** The weekly data file written by `epinet site-data` (schema 1). */

export interface Forecast {
  step: number;
  week_start: string;
  week_end: string;
  /** Cases at the quantiles 2.5, 10, 25, 50, 75, 90 and 97.5%. */
  cases: number[];
  outbreak_chance: number | null;
}

export interface District {
  code: string;
  name: { en: string; si: string; ta: string };
  province: string;
  population: number;
  official: { week_end: string; cases: number | null }[];
  forecast: Forecast[];
}

export interface SiteData {
  schema: number;
  issued: string;
  made: string;
  model: string;
  version: number;
  quantiles: number[];
  newest_official_week_end: string;
  districts: District[];
}

/** Pushed each week to the live-forecasts branch, so the site needs no rebuild. */
export const DATA_URL =
  process.env.NEXT_PUBLIC_DATA_URL ??
  "https://raw.githubusercontent.com/n1wan7ha/epi-net_dengue/live-forecasts/site/latest.json";

export const BAND_EDGES = [0.25, 0.5, 0.75];

/** 0 low, 1 moderate, 2 high, 3 very high; null when there is no forecast. */
export function band(chance: number | null | undefined): number | null {
  if (chance === null || chance === undefined) return null;
  return BAND_EDGES.filter((edge) => chance >= edge).length;
}

export const MEDIAN = 3;
