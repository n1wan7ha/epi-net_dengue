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

/** Day, month, year, hour and minute in Sri Lanka (UTC+5:30). A plain date keeps its own day. */
function parts(iso: string) {
  const at = new Date(iso.length === 10 ? `${iso}T00:00:00Z` : Date.parse(iso) + 330 * 60_000);
  return { day: at.getUTCDate(), month: at.getUTCMonth(), year: at.getUTCFullYear(), time: at.toISOString().slice(11, 16) };
}

/**
 * Dates in the reader's language, always in Sri Lanka time. The month names are our own: browsers
 * do not agree on them (newer ones write the traditional Sinhala months), and the server must
 * write the same text as every browser.
 */
export function formatDate(iso: string, locale: Locale): string {
  const { year } = parts(iso);
  return locale === "si" ? `${year} ${formatShortDate(iso, locale)}` : `${formatShortDate(iso, locale)} ${year}`;
}

export function formatNumber(value: number, locale: Locale, digits = 0): string {
  const tag = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[locale];
  return new Intl.NumberFormat(tag, { maximumFractionDigits: digits }).format(value);
}

/** Day and month only. */
export function formatShortDate(iso: string, locale: Locale): string {
  const { day, month } = parts(iso);
  const name = DICTIONARIES[locale].months[month];
  return locale === "si" ? `${name} ${day}` : `${day} ${name}`;
}

/** "28 Dec – 3 Jan": the first and the last day of a week. */
export function formatWeek(week: { week_start: string; week_end: string }, locale: Locale): string {
  return `${formatShortDate(week.week_start, locale)} – ${formatShortDate(week.week_end, locale)}`;
}

/** Day, month and time in Sri Lanka, for advisories. */
export function formatDateTime(iso: string, locale: Locale): string {
  return `${formatShortDate(iso, locale)}, ${parts(iso).time}`;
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
