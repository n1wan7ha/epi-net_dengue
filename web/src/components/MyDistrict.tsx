"use client";

import { geoCentroid, geoContains, geoDistance } from "d3-geo";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import Link from "next/link";
import { useState } from "react";
import { band, type District, hasEnded, MEDIAN } from "@/lib/data";
import { type Dictionary, type Locale, formatChance, formatDate, formatNumber } from "@/lib/i18n";

type Shapes = FeatureCollection<Geometry, { code: string; name: string }>;
type Status = "idle" | "locating" | "denied" | "unavailable" | "outside";

/** A point just off the coast (a beach, a boat, GPS drift) still finds its district within this distance. */
const NEAR_KM = 15;
const EARTH_KM = 6371;

/** The district that contains the point, or the nearest one if the point is just outside. */
export function findDistrict(shapes: Shapes, lon: number, lat: number): { code: string; inside: boolean } | null {
  const point: [number, number] = [lon, lat];
  const inside = shapes.features.find((f) => geoContains(f, point));
  if (inside) return { code: inside.properties.code, inside: true };
  let best: { code: string; km: number } | null = null;
  for (const f of shapes.features) {
    const km = nearestKm(f, point);
    if (!best || km < best.km) best = { code: f.properties.code, km };
  }
  return best && best.km <= NEAR_KM ? { code: best.code, inside: false } : null;
}

/** Distance to the closest border point of a district (good enough within a few km). */
function nearestKm(feature: Feature<Geometry>, point: [number, number]): number {
  const g = feature.geometry;
  const rings = g.type === "Polygon" ? g.coordinates : g.type === "MultiPolygon" ? g.coordinates.flat() : [];
  let min = geoDistance(geoCentroid(feature), point) * EARTH_KM;
  for (const ring of rings) {
    for (const c of ring) min = Math.min(min, geoDistance(c as [number, number], point) * EARTH_KM);
  }
  return min;
}

/**
 * "Your district": finds the district from the device's location and shows its forecast.
 * The location is read only after a click, used once in the browser, and dropped.
 */
export function MyDistrict({
  shapes,
  districts,
  step,
  locale,
  dict,
  onFound,
}: {
  shapes: Shapes;
  districts: District[];
  step: number;
  locale: Locale;
  dict: Dictionary;
  onFound: (code: string) => void;
}) {
  const t = dict.home.mine;
  const [status, setStatus] = useState<Status>("idle");
  const [found, setFound] = useState<{ code: string; inside: boolean } | null>(null);

  function locate() {
    if (!("geolocation" in navigator)) {
      setStatus("unavailable");
      return;
    }
    setStatus("locating");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const result = findDistrict(shapes, coords.longitude, coords.latitude);
        setFound(result);
        setStatus(result ? "idle" : "outside");
        if (result) onFound(result.code);
      },
      (error) => setStatus(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable"),
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 0 },
    );
  }

  const district = found ? districts.find((d) => d.code === found.code) : undefined;
  const forecast = district?.forecast.find((f) => f.step === step);
  const latest = district?.official.filter((o) => o.cases !== null).at(-1);
  const chance = forecast?.outbreak_chance ?? null;
  const level = band(chance);
  const message = { locating: t.locating, denied: t.denied, unavailable: t.unavailable, outside: t.outside }[
    status as Exclude<Status, "idle">
  ];

  return (
    <section aria-labelledby="my-district" className="rounded-lg border border-line bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 id="my-district" className="text-base font-semibold">
          {t.title}
        </h2>
        <button
          type="button"
          onClick={locate}
          disabled={status === "locating"}
          className="rounded border border-line bg-page px-3 py-1.5 text-sm font-medium hover:border-ink disabled:opacity-60"
        >
          {t.button}
        </button>
        {!district && <p className="text-sm text-ink-2">{t.intro}</p>}
      </div>
      <p className="mt-1 text-xs text-ink-2">{t.privacy}</p>
      <p aria-live="polite" className="mt-1 text-sm">
        {message}
      </p>
      {district && forecast && (
        <div className="mt-2">
          <p className="text-lg font-semibold">
            {district.name[locale]}
            {!found?.inside && <span className="ml-2 text-sm font-normal text-ink-2">({t.nearby})</span>}
          </p>
          {hasEnded(forecast.week_end) && <p className="mt-1 text-sm text-ink-2">{dict.home.estimate}</p>}
          <dl className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-sm text-ink-2">
                {t.chance} ({formatDate(forecast.week_end, locale)})
              </dt>
              <dd className="text-xl font-semibold">
                {chance === null ? "–" : formatChance(chance, locale)}
                {level !== null && (
                  <span className="ml-2 text-sm font-normal text-ink-2">{dict.home.bands[level]}</span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-ink-2">{t.likely}</dt>
              <dd className="text-xl font-semibold">
                {formatNumber(Math.round(forecast.cases[MEDIAN]), locale)}
                <span className="ml-2 text-sm font-normal text-ink-2">
                  {t.range}: {formatNumber(Math.round(forecast.cases[1]), locale)}–
                  {formatNumber(Math.round(forecast.cases[5]), locale)}
                </span>
              </dd>
            </div>
            {forecast.usual != null && (
              <div>
                <dt className="text-sm text-ink-2">{t.usual}</dt>
                <dd className="text-xl font-semibold">
                  {t.upTo.replace("{n}", formatNumber(Math.round(forecast.usual), locale))}
                </dd>
              </div>
            )}
            {latest && latest.cases !== null && (
              <div>
                <dt className="text-sm text-ink-2">
                  {t.latest} ({formatDate(latest.week_end, locale)})
                </dt>
                <dd className="text-xl font-semibold">{formatNumber(latest.cases, locale)}</dd>
              </div>
            )}
          </dl>
          <p className="mt-2 text-sm text-ink-2">{dict.home.notPersonal}</p>
          <p className="mt-1 text-sm">
            <Link href={`/${locale}/safety/#hospitals`} className="underline underline-offset-2">
              {t.hospitals}
            </Link>
          </p>
        </div>
      )}
    </section>
  );
}
