import { describe, expect, test } from "vitest";
import { band, type Forecast, goodForecast, hasEnded, nextDue, type SiteData, sriLankaToday } from "@/lib/data";
import { formatChance, formatDate, formatDateTime, formatWeek, getDictionary, LOCALES } from "@/lib/i18n";
import { oftenTooLow, openWeeks, startWeek, weeksAhead } from "@/lib/level";
import { shareText } from "@/lib/share";
import { readHash, slug, viewHash } from "@/lib/view";

const days: [string, string][] = [
  ["2026-12-21", "2026-12-27"],
  ["2026-12-28", "2027-01-03"],
  ["2027-01-04", "2027-01-10"],
];
const forecast: Forecast[] = days.map(([week_start, week_end], i) => ({
  step: i + 1, week_start, week_end, cases: [1, 2, 3, 4, 5, 6, 7], outbreak_chance: 0.5,
}));

function file(): SiteData {
  return {
    schema: 1, issued: "2026-12-29T06:30:00+00:00", made: "2026-12-29T13:53:45+00:00", model: "m", version: 1,
    quantiles: [0.025, 0.1, 0.25, 0.5, 0.75, 0.9, 0.975], newest_official_week_end: "2026-12-20",
    districts: Array.from({ length: 25 }, (_, i) => ({
      code: `D${i}`, name: { en: "a", si: "a", ta: "a" }, province: "p", population: 1,
      official: [{ week_end: "2026-12-20", cases: 3 }], forecast: structuredClone(forecast),
    })),
  };
}

describe("weeks", () => {
  test("both pages start with the week that holds today", () => {
    expect(startWeek(forecast, "2026-12-27").step).toBe(1);
    expect(startWeek(forecast, "2026-12-28").step).toBe(2);
    expect(startWeek(forecast, "2027-01-03").step).toBe(2);
    expect(startWeek(forecast, "2027-01-04").step).toBe(3);
  });
  test("when every week is over, the last one is shown and none is open", () => {
    expect(openWeeks(forecast, "2027-02-01")).toEqual([]);
    expect(startWeek(forecast, "2027-02-01").step).toBe(3);
  });
  test("a week is over on the day after its last day", () => {
    expect(hasEnded("2026-12-27", "2026-12-27")).toBe(false);
    expect(hasEnded("2026-12-27", "2026-12-28")).toBe(true);
  });
  test("weeks ahead are counted over the new year", () => {
    expect(forecast.map((f) => weeksAhead(f, "2026-12-30"))).toEqual([0, 0, 1]);
  });
  test("today is the day in Sri Lanka, not in the reader's time zone", () => {
    expect(sriLankaToday(Date.parse("2026-12-27T18:29:00Z"))).toBe("2026-12-27");
    expect(sriLankaToday(Date.parse("2026-12-27T18:30:00Z"))).toBe("2026-12-28");
  });
  test("a week is written with both its ends", () => {
    expect(formatWeek(forecast[1], "en")).toBe("28 Dec – 3 Jan");
  });
  test("dates use our own month names and Sri Lanka's day", () => {
    expect(formatDate("2026-12-20", "en")).toBe("20 Dec 2026");
    expect(formatDate("2026-12-20", "si")).toBe("2026 දෙසැ 20");
    expect(formatDate("2026-12-20", "ta")).toBe("20 டிச. 2026");
    expect(formatDate("2026-12-31T19:00:00+00:00", "en")).toBe("1 Jan 2027");
    expect(formatDateTime("2026-12-29T12:30:00+05:30", "en")).toBe("29 Dec, 12:30");
  });
  test("the months that were often too low", () => {
    expect([1, 4, 6, 11, 12].map((m) => oftenTooLow(`2027-${String(m).padStart(2, "0")}-10`))).toEqual([true, true, false, true, true]);
  });
});

describe("chances", () => {
  test("levels change at 25%, 50% and 75%", () => {
    expect([0, 0.249, 0.25, 0.5, 0.749, 0.75, 1].map(band)).toEqual([0, 0, 1, 2, 2, 3, 3]);
    expect(band(null)).toBeNull();
  });
  test("never 0% or 100%, and rounded down so the level fits", () => {
    expect(formatChance(0, "en")).toBe("under 3%");
    expect(formatChance(1, "en")).toBe("over 97%");
    expect(formatChance(0.748, "en")).toBe("74%");
  });
});

describe("a damaged forecast file is not shown", () => {
  test("a good file passes", () => expect(goodForecast(file())).toBe(true));
  test.each<[string, (f: SiteData) => unknown]>([
    ["a district is missing", (f) => f.districts.pop()],
    ["a district is there twice", (f) => (f.districts[1].code = "D0")],
    ["a week is missing in one district", (f) => f.districts[4].forecast.pop()],
    ["no weeks at all", (f) => f.districts.forEach((d) => (d.forecast = []))],
    ["ranges out of order", (f) => f.districts[2].forecast[0].cases.reverse()],
    ["below zero", (f) => (f.districts[2].forecast[0].cases[0] = -1)],
    ["a value is missing", (f) => f.districts[2].forecast[0].cases.pop()],
    ["a broken date", (f) => (f.issued = "soon")],
    ["a newer kind of file", (f) => (f.schema = 2)],
    ["nothing in it", (f) => Object.keys(f).forEach((k) => delete (f as unknown as Record<string, unknown>)[k])],
  ])("%s", (_, spoil) => {
    const f = file();
    spoil(f);
    expect(goodForecast(f)).toBe(false);
  });
});

const place = { ...file().districts[0], name: { en: "Nuwara Eliya", si: "a", ta: "a" } };

describe("a shared link", () => {
  test("opens the same district and week", () => {
    expect(readHash(viewHash(place, "2026-12-28"))).toEqual({ place: slug(place), week: "2026-12-28" });
  });
  test("keeps the district after the #, which browsers never send to the host", () => {
    const url = new URL(`https://example.org/en/${viewHash(place, "2026-12-28")}`);
    expect(url.pathname + url.search).toBe("/en/");
  });
  test.each(["", "#map", "#places", "#district=", "#district=<b>", "#week=2026-12-28"])("ignores %s", (hash) => {
    expect(readHash(hash)).toBeNull();
  });
  test("keeps the district when the week is not a date", () => {
    expect(readHash("#district=galle&week=soon")).toEqual({ place: "galle", week: null });
  });
});

test.each(LOCALES)("the headline names the level exactly as the scale does: %s", (locale) => {
  const { levels, say } = getDictionary(locale).now;
  say.forEach((sentence, i) => expect(sentence.toLowerCase().endsWith(` ${levels[i].toLowerCase()}`)).toBe(true));
});

test.each(LOCALES)("every garden item has a tip: %s", (locale) => {
  const { items, tips } = getDictionary(locale).now;
  expect(tips).toHaveLength(items.length);
});

describe("the shared message", () => {
  test("carries its own dates, range and warning", () => {
    expect(shareText("Dengue may be higher", place, forecast[1], "2026-12-29T13:53:45+00:00", "en", getDictionary("en"))).toBe(
      "Dengue may be higher.\n" +
        "Forecast for 28 Dec – 3 Jan: about 4 reported cases in the whole district, 80% range 2–6. Made on 29 Dec 2026; it can be wrong.\n" +
        "Empty standing water once a week. For fever, use only paracetamol.\n" +
        "https://epi-net-dengue.vercel.app/en/#district=nuwara-eliya&week=2026-12-28",
    );
  });
  test.each(LOCALES)("has nothing left to fill in: %s", (locale) => {
    expect(shareText("x", place, forecast[1], "2026-12-29", locale, getDictionary(locale))).not.toMatch(/[{}]|undefined|NaN/);
  });
});

test("the next forecast is due a week after the last", () => {
  expect(formatDate(nextDue("2026-12-29T06:30:00+00:00"), "en")).toBe("5 Jan 2027");
});
