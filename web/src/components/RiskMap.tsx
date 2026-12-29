"use client";

import { geoMercator, geoPath } from "d3-geo";
import type { FeatureCollection, Geometry } from "geojson";
import { useMemo, useState } from "react";
import { band, type District } from "@/lib/data";
import { type Locale, formatChance } from "@/lib/i18n";

type Districts = FeatureCollection<Geometry, { code: string; name: string }>;

const WIDTH = 360;
const HEIGHT = 520;
/** Width to height, to keep the place of the map free while its borders load. */
export const MAP_SHAPE = `${WIDTH} / ${HEIGHT}`;
export const BAND_COLOURS = ["var(--band-1)", "var(--band-2)", "var(--band-3)", "var(--band-4)"];

interface Props {
  shapes: Districts;
  districts: District[];
  step: number;
  selected: string;
  onSelect: (code: string) => void;
  locale: Locale;
  bands: string[];
  noData: string;
  title: string;
}

/** The 25 districts coloured by the chance of an outbreak in one forecast week. */
export function RiskMap({ shapes, districts, step, selected, onSelect, locale, bands, noData, title }: Props) {
  const [hover, setHover] = useState<string | null>(null);
  const paths = useMemo(() => {
    const projection = geoMercator().fitSize([WIDTH, HEIGHT], shapes);
    const path = geoPath(projection);
    return shapes.features.map((f) => ({ code: f.properties.code, d: path(f) ?? "" }));
  }, [shapes]);
  const byCode = new Map(districts.map((d) => [d.code, d]));

  function describe(code: string) {
    const district = byCode.get(code);
    const chance = district?.forecast.find((f) => f.step === step)?.outbreak_chance ?? null;
    const level = band(chance);
    return {
      name: district?.name[locale] ?? code,
      chance,
      level,
      label:
        level === null
          ? noData
          : `${bands[level]}, ${formatChance(chance ?? 0, locale)}`,
    };
  }

  const shown = hover ?? selected;
  const info = describe(shown);
  // Draw the selected and hovered districts last, so their outline is not hidden.
  const ordered = [...paths].sort(
    (a, b) => Number(a.code === selected || a.code === hover) - Number(b.code === selected || b.code === hover),
  );

  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="group" aria-label={title} className="h-auto w-full max-w-sm">
        {ordered.map(({ code, d }) => {
          const { level, name, label } = describe(code);
          const active = code === selected;
          return (
            <path
              key={code}
              d={d}
              role="button"
              tabIndex={0}
              aria-pressed={active}
              aria-label={`${name}: ${label}`}
              fill={level === null ? "var(--no-data)" : BAND_COLOURS[level]}
              stroke={active || code === hover ? "var(--ink)" : "var(--map-line)"}
              strokeWidth={active ? 3.5 : code === hover ? 2 : 0.7}
              className="cursor-pointer outline-none focus-visible:stroke-[var(--focus)] focus-visible:stroke-[3]"
              onClick={() => onSelect(code)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(code);
                }
              }}
              onPointerEnter={() => setHover(code)}
              onPointerLeave={() => setHover(null)}
              onFocus={() => setHover(code)}
              onBlur={() => setHover(null)}
            />
          );
        })}
      </svg>
      <figcaption aria-live="polite" className="mt-1 text-sm">
        <span className="font-semibold">{info.name}</span>: {info.label}
      </figcaption>
      <ul className="mt-3 space-y-1 text-sm" aria-label={title}>
        {bands.map((text, i) => (
          <li key={text} className="flex items-center gap-2">
            <span aria-hidden="true" className="inline-block h-3 w-5 rounded-sm" style={{ background: BAND_COLOURS[i] }} />
            {text}
          </li>
        ))}
        <li className="flex items-center gap-2">
          <span aria-hidden="true" className="inline-block h-3 w-5 rounded-sm border border-line" style={{ background: "var(--no-data)" }} />
          {noData}
        </li>
      </ul>
    </figure>
  );
}
