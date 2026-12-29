import type { CSSProperties } from "react";
import type { Forecast } from "./data";
import { sriLankaToday } from "./data";

/** Colours for one level (0 low to 3 very high), as CSS variables for `.level`, `.gauge` and `.weeks`. */
export function levelStyle(level: number | null): CSSProperties {
  const back = level === null ? "var(--no-data)" : `var(--band-${level + 1})`;
  const text = level === null ? "var(--ink)" : level > 1 ? "#fff" : "#16302b";
  return { "--c": back, "--t": text } as CSSProperties;
}

/** Forecast weeks that are not over yet. */
export function openWeeks(forecast: Forecast[], today = sriLankaToday()): Forecast[] {
  return forecast.filter((f) => f.week_end >= today);
}

/** The week both the home page and the map start with: the one that holds today. */
export function startWeek(forecast: Forecast[], today = sriLankaToday()): Forecast {
  return openWeeks(forecast, today)[0] ?? forecast[forecast.length - 1];
}

/** 0 for the week that holds today, 1 for the next one, and so on. */
export function weeksAhead(f: Forecast, today = sriLankaToday()): number {
  if (f.week_start <= today) return 0;
  const days = (Date.parse(f.week_start) - Date.parse(today)) / 86_400_000;
  return Math.ceil(days / 7);
}

/** Months in which our tests on 2020-2025 found the forecasts too low more often than they should be. */
export function oftenTooLow(weekEnd: string): boolean {
  return [1, 4, 11, 12].includes(Number(weekEnd.slice(5, 7)));
}
