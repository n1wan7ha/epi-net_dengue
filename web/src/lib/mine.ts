import { useSyncExternalStore } from "react";
import { sriLankaToday } from "./data";

export const KINDS = ["work", "school", "trip", "family"] as const;
export type Kind = (typeof KINDS)[number];

/** What a visitor chose. It stays in this browser and is never sent anywhere. */
export interface Mine {
  district: string;
  places: { kind: Kind; code: string }[];
  /** Garden items cleared, and the Monday of the week they were cleared in. */
  cleared: number[];
  week: string;
}

const KEY = "epinet-mine";
const START: Mine = { district: "LKA.001.001", places: [], cleared: [], week: "" };
let current: Mine | null = null;
const listeners = new Set<() => void>();

/** The Monday of this week in Sri Lanka, so the checklist starts again each week. */
export function monday(today = sriLankaToday()): string {
  const day = new Date(`${today}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7));
  return day.toISOString().slice(0, 10);
}

function read(): Mine {
  if (current) return current;
  let saved: Partial<Mine> = {};
  try {
    saved = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Mine>;
  } catch {
    // storage is blocked or damaged: start fresh
  }
  const places = Array.isArray(saved.places)
    ? saved.places.filter((p) => KINDS.includes(p?.kind) && typeof p?.code === "string")
    : [];
  const week = monday();
  const cleared = saved.week === week && Array.isArray(saved.cleared) ? saved.cleared : [];
  const district = typeof saved.district === "string" ? saved.district : START.district;
  current = { district, places, cleared, week };
  return current;
}

export function change(part: Partial<Mine>): void {
  current = { ...read(), ...part, week: monday() };
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // private windows may refuse: the choice then lasts until the page closes
  }
  listeners.forEach((tell) => tell());
}

function subscribe(tell: () => void): () => void {
  listeners.add(tell);
  return () => listeners.delete(tell);
}

export function useMine(): Mine {
  return useSyncExternalStore(subscribe, read, () => START);
}
