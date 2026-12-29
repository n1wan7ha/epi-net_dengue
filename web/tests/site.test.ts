import { existsSync, readdirSync, readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { ALERTS_URL, DATA_URL, DRIVERS_URL, WEATHER_URL } from "@/lib/data";
import { getDictionary, LOCALES } from "@/lib/i18n";

function texts(tree: unknown, path = ""): [string, string][] {
  if (typeof tree === "string") return [[path, tree]];
  return Object.entries(tree as object).flatMap(([key, value]) => texts(value, path ? `${path}.${key}` : key));
}
const braces = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();

describe.each(["si", "ta"] as const)("%s has every text", (locale) => {
  const english = texts(getDictionary("en"));
  const other = new Map(texts(getDictionary(locale)));
  test("the same texts as English, none more and none missing", () => {
    expect([...other.keys()].sort()).toEqual(english.map(([key]) => key).sort());
  });
  test("no empty text, and the same places to fill in", () => {
    for (const [key, text] of english) {
      expect(text === "" || other.get(key) !== "", key).toBe(true);
      expect(braces(other.get(key) ?? ""), key).toEqual(braces(text));
    }
  });
  test("health and warning texts are translated, not left in English", () => {
    const left = english.filter(([key, text]) => /^(safety|fever|weather|now)\./.test(key) && !key.endsWith(".id") && other.get(key) === text);
    expect(left).toEqual([]);
  });
});

describe("the offline copy", () => {
  const worker = readFileSync("public/sw.js", "utf8");
  test("saves every page of the site", () => {
    const pages = readdirSync("src/app/[lang]", { withFileTypes: true })
      .filter((d) => d.isDirectory() && existsSync(`src/app/[lang]/${d.name}/page.tsx`))
      .map((d) => `${d.name}/`);
    const saved = JSON.parse(worker.match(/\["", ([^\]]+)\]/)![0]) as string[];
    expect(saved.sort()).toEqual(["", ...pages].sort());
    expect(JSON.parse(worker.match(/LANGS = (\[.+?\])/)![1])).toEqual([...LOCALES]);
  });
  test("saves the data files the site asks for", () => {
    const live = worker.match(/LIVE = "(.+?)"/)![1];
    const names = JSON.parse(worker.match(/DATA_FILES = (\[.+?\])/)![1]) as string[];
    expect(names.map((name) => `${live}/${name}.json`).sort()).toEqual([DATA_URL, ALERTS_URL, DRIVERS_URL, WEATHER_URL].sort());
  });
});

test("the map has 25 different districts", () => {
  const map = JSON.parse(readFileSync("public/data/districts.geojson", "utf8")) as { features: { properties: { code: string } }[] };
  expect(new Set(map.features.map((f) => f.properties.code)).size).toBe(25);
  expect(map.features).toHaveLength(25);
});
