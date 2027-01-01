import { useSyncExternalStore } from "react";
import type { District } from "./data";

/**
 * A district looked at for now: from a shared link, or one of the visitor's places.
 * It never replaces the district they saved.
 */
export interface View {
  /** A district's short name in links, such as "nuwara-eliya". */
  place: string;
  /** The Monday of a week, or null for the usual first week. */
  week: string | null;
}

/** undefined: the address has not been read yet. */
let current: View | null | undefined;
const listeners = new Set<() => void>();

export function slug(district: District): string {
  return district.name.en.toLowerCase().replace(/[^a-z]+/g, "-");
}

/**
 * The part of a shared link after "#". Browsers do not send that part to the website's host,
 * so a district, which may come from someone's location, stays on the device.
 */
export function viewHash(district: District, week: string): string {
  return `#district=${slug(district)}&week=${week}`;
}

export function readHash(hash: string): View | null {
  const asked = new URLSearchParams(hash.replace(/^#/, ""));
  const place = asked.get("district");
  const week = asked.get("week");
  if (!place || !/^[a-z-]{3,30}$/.test(place)) return null;
  return { place, week: week && /^\d{4}-\d\d-\d\d$/.test(week) ? week : null };
}

function read(): View | null {
  if (current === undefined) current = readHash(window.location.hash);
  return current;
}

/** Look at a district without saving it, or go back to the saved one with null. */
export function look(view: View | null): void {
  current = view;
  listeners.forEach((tell) => tell());
}

function subscribe(tell: () => void): () => void {
  const moved = () => {
    const asked = readHash(window.location.hash);
    if (asked) look(asked); // other links on the page, such as #map, change nothing
  };
  listeners.add(tell);
  window.addEventListener("hashchange", moved);
  return () => {
    listeners.delete(tell);
    window.removeEventListener("hashchange", moved);
  };
}

export function useView(): View | null {
  return useSyncExternalStore(subscribe, read, () => null);
}
