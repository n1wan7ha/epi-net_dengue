/** The weekly data file written by `epinet site-data` (schema 1). */

export interface Forecast {
  step: number;
  week_start: string;
  week_end: string;
  /** Cases at the quantiles 2.5, 10, 25, 50, 75, 90 and 97.5%. */
  cases: number[];
  outbreak_chance: number | null;
  /** The usual level in cases: an unusually high week has more than this. Absent in older files. */
  usual?: number | null;
}

/** Today's date in Sri Lanka (UTC+5:30), as YYYY-MM-DD. */
export function sriLankaToday(now = Date.now()): string {
  return new Date(now + 330 * 60_000).toISOString().slice(0, 10);
}

/** A forecast week that is already over: its bulletin is simply not out yet. */
export function hasEnded(weekEnd: string, today = sriLankaToday()): boolean {
  return weekEnd < today;
}

/** A new forecast is made every 7 days. */
export function nextDue(issued: string): string {
  return new Date(Date.parse(issued) + 7 * 86_400_000).toISOString();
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

/** Written beside latest.json by `epinet drivers` and `epinet weather-data`. */
const besides = (name: string) => DATA_URL.replace(/[^/]*$/, name);
export const DRIVERS_URL = besides("drivers.json");
export const WEATHER_URL = besides("weather.json");

/** Parts of one forecast by input group, on the log scale of the model. */
export interface Drivers {
  code: string;
  predicted: number;
  groups: Record<string, number>;
  /** Groups that were partly not published yet at the issue time. */
  filled: string[];
}

export interface DriversFile {
  issued: string;
  steps: { step: number; expected: number; districts: Drivers[] }[];
}

export interface WeatherFile {
  usual_years: [number, number];
  week_ends: string[];
  districts: { code: string; rain_mm: number[]; rain_usual_mm: number[]; temp_c: number[]; temp_usual_c: number[] }[];
}

export const BAND_EDGES = [0.25, 0.5, 0.75];

/** 0 low, 1 moderate, 2 high, 3 very high; null when there is no forecast. */
export function band(chance: number | null | undefined): number | null {
  if (chance === null || chance === undefined) return null;
  return BAND_EDGES.filter((edge) => chance >= edge).length;
}

export const MEDIAN = 3;
export const DISTRICT_COUNT = 25;

/**
 * Whether a forecast file can be shown. `epinet site-data` makes the full check before it
 * publishes; this one catches a file that was damaged or cut short on its way here.
 */
export function goodForecast(file: SiteData): boolean {
  try {
    const { districts, issued, newest_official_week_end: newest } = file;
    const weeks = districts[0].forecast.map((f) => f.week_end).join();
    return (
      file.schema === 1 &&
      Number.isFinite(Date.parse(issued)) &&
      Number.isFinite(Date.parse(newest)) &&
      new Set(districts.map((d) => d.code)).size === DISTRICT_COUNT &&
      weeks !== "" &&
      districts.every(
        (d) =>
          d.forecast.map((f) => f.week_end).join() === weeks &&
          d.forecast.every(
            (f) => f.cases.length === 7 && f.cases.every((c, i) => Number.isFinite(c) && c >= (f.cases[i - 1] ?? 0)),
          ),
      )
    );
  } catch {
    return false;
  }
}

/** Severe-weather advisories saved by `epinet dmc-alerts` every 30 minutes (schema 1). */
export interface Advisory {
  kind: "cyclone" | "flood" | "heavy_rain" | "thunderstorm" | "wind" | "special";
  title: string;
  tamil: boolean;
  issued: string;
  url: string;
}

export interface Alerts {
  schema: number;
  checked: string;
  source: string;
  landslides: string;
  items: Advisory[];
}

export const ALERTS_URL =
  process.env.NEXT_PUBLIC_ALERTS_URL ??
  "https://raw.githubusercontent.com/n1wan7ha/epi-net_dengue/live-forecasts/site/alerts.json";

/** Advisories this recent are shown; DMC issues new ones when a warning continues. */
export const ALERT_HOURS = 24;
/** If the file is older than this, the banner says the check is late. */
export const ALERT_STALE_HOURS = 12;

/** Hospitals from OpenStreetMap, saved by `epinet hospitals-build` (schema 1, ODbL). */
export interface Hospital {
  name: string;
  name_si: string;
  name_ta: string;
  lat: number;
  lon: number;
  district: string;
  osm: string;
}

export interface Hospitals {
  schema: number;
  osm_base: string;
  licence: string;
  districts: Record<string, { en: string; si: string; ta: string }>;
  hospitals: Hospital[];
}

export const HOSPITALS_URL = "/data/hospitals.json";

/** Great-circle distance in kilometres. */
export function kilometres(a: [number, number], b: [number, number]): number {
  const rad = Math.PI / 180;
  const [lat1, lon1, lat2, lon2] = [a[0] * rad, a[1] * rad, b[0] * rad, b[1] * rad];
  const h =
    Math.sin((lat2 - lat1) / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin((lon2 - lon1) / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

/** Give up on a copy after this long, so a bad connection ends in a message and not in endless loading. */
const WAIT_MS = 12_000;

/** The newest forecast file, or its saved copy. A damaged file counts as not loaded. */
export function loadForecast(): Promise<SiteData> {
  return load<SiteData>([DATA_URL, "/data/latest.json"], goodForecast);
}

const loading = new Map<string, Promise<unknown>>();

/** Fetch the first good copy. Parts of a page asking for the same file share one request. */
export function load<T>(urls: string[], good: (file: T) => boolean = () => true): Promise<T> {
  const key = urls.join(" ");
  let pending = loading.get(key) as Promise<T> | undefined;
  if (!pending) {
    pending = fetchFirst<T>(urls, good);
    pending.catch(() => loading.delete(key));
    loading.set(key, pending);
  }
  return pending;
}

async function fetchFirst<T>(urls: string[], good: (file: T) => boolean): Promise<T> {
  for (const url of urls) {
    try {
      const response = await fetch(url, { cache: "no-cache", signal: AbortSignal.timeout(WAIT_MS) });
      if (!response.ok) continue;
      const file = (await response.json()) as T;
      if (good(file)) return file;
    } catch {
      // try the next copy
    }
  }
  throw new Error("not found");
}
