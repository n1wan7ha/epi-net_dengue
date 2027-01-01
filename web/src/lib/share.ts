import { type District, type Forecast, MEDIAN } from "./data";
import { type Dictionary, type Locale, formatDate, formatNumber, formatWeek } from "./i18n";
import { viewHash } from "./view";

const SITE = "https://epi-net-dengue.vercel.app";

/** The WhatsApp message. It is read days later and by others, so it carries its own dates and range. */
export function shareText(sentence: string, district: District, week: Forecast, made: string, locale: Locale, dict: Dictionary): string {
  const n = (value: number) => formatNumber(Math.round(value), locale);
  const numbers = dict.now.shareNumbers
    .replace("{days}", formatWeek(week, locale))
    .replace("{n}", n(week.cases[MEDIAN]))
    .replace("{low}", n(week.cases[1]))
    .replace("{high}", n(week.cases[5]))
    .replace("{date}", formatDate(made, locale));
  return `${sentence}.\n${numbers}\n${dict.now.shareTip}\n${SITE}/${locale}/${viewHash(district, week.week_start)}`;
}
