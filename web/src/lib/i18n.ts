import en from "@/dictionaries/en.json";
import si from "@/dictionaries/si.json";
import ta from "@/dictionaries/ta.json";

export const LOCALES = ["en", "si", "ta"] as const;
export type Locale = (typeof LOCALES)[number];
export type Dictionary = typeof en;

const DICTIONARIES: Record<Locale, Dictionary> = { en, si, ta };

export function hasLocale(value: string): value is Locale {
  return (LOCALES as readonly string[]).includes(value);
}

export function getDictionary(locale: Locale): Dictionary {
  return DICTIONARIES[locale];
}

/** Dates in the reader's language, always in Sri Lanka time. */
export function formatDate(iso: string, locale: Locale): string {
  const tag = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[locale];
  return new Intl.DateTimeFormat(tag, {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Colombo",
  }).format(new Date(iso.length === 10 ? `${iso}T12:00:00+05:30` : iso));
}

export function formatNumber(value: number, locale: Locale, digits = 0): string {
  const tag = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[locale];
  return new Intl.NumberFormat(tag, { maximumFractionDigits: digits }).format(value);
}

/** Day and month only, for chart axes. */
export function formatShortDate(iso: string, locale: Locale): string {
  const tag = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[locale];
  return new Intl.DateTimeFormat(tag, { day: "numeric", month: "short", timeZone: "Asia/Colombo" }).format(
    new Date(`${iso}T12:00:00+05:30`),
  );
}

/** Day, month and time in Sri Lanka, for advisories. */
export function formatDateTime(iso: string, locale: Locale): string {
  const tag = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[locale];
  return new Intl.DateTimeFormat(tag, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Asia/Colombo",
  }).format(new Date(iso));
}

/**
 * A forecast chance as text. The model gives ranges only down to 2.5% and up to 97.5%,
 * so beyond them it cannot honestly say 0% or 100%: it says "under 3%" or "over 97%".
 * `compact` gives "<3%" and ">97%" for narrow chart labels.
 */
export function formatChance(chance: number, locale: Locale, compact = false): string {
  const t = DICTIONARIES[locale].home;
  const pct = (v: number) => `${formatNumber(v, locale)}%`;
  if (chance >= 0.975) return compact ? `>${pct(97)}` : t.chanceOver.replace("{pct}", pct(97));
  if (chance < 0.03) return compact ? `<${pct(3)}` : t.chanceUnder.replace("{pct}", pct(3));
  // Rounded down, so 74.8% shows as 74% and sits in the same band as the colours and counts.
  return pct(Math.floor(chance * 100));
}
