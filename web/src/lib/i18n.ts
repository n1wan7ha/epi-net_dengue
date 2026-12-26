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
