"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import maplibregl from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { getToken } from "@/lib/api";
import { input } from "./ui";

// Vector tiles from our own API (PostGIS ST_AsMVT). No outside map service is used, so the
// map works with no internet at the viva; there is no street background for that reason.
function tiles(layer: string, step: number): string {
  return `${window.location.origin}/api/v1/tiles/{z}/{x}/{y}.mvt?layer=${layer}&step=${step}`;
}

const BANDS = [
  { edge: 0, colour: "#eff3ff", label: "under 25%" },
  { edge: 0.25, colour: "#bdd7e7", label: "25–50%" },
  { edge: 0.5, colour: "#6baed6", label: "50–75%" },
  { edge: 0.75, colour: "#2171b5", label: "75% or more" },
];

export function DemoMap() {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [step, setStep] = useState(3);

  useEffect(() => {
    if (!box.current) return;
    const m = new maplibregl.Map({
      container: box.current,
      center: [80.7, 7.85],
      zoom: 6.6,
      minZoom: 6,
      maxZoom: 16,
      attributionControl: { compact: true, customAttribution: "Districts: OCHA (CC BY-IGO)" },
      // The signed-in account's token goes with every tile request.
      transformRequest: (url) => {
        const token = getToken();
        return token && url.includes("/api/v1/tiles/") ? { url, headers: { Authorization: `Bearer ${token}` } } : { url };
      },
      style: {
        version: 8,
        sources: {
          risk: { type: "vector", tiles: [tiles("district_risk", 3)], maxzoom: 12 },
          grid: { type: "vector", tiles: [tiles("public_grid_500m", 3)], minzoom: 8, maxzoom: 16 },
        },
        layers: [
          { id: "background", type: "background", paint: { "background-color": "#f8fafc" } },
          {
            id: "risk",
            type: "fill",
            source: "risk",
            "source-layer": "district_risk",
            paint: {
              "fill-color": ["step", ["to-number", ["get", "outbreak_chance"], 0], ...BANDS.flatMap((b, i) => (i === 0 ? [b.colour] : [b.edge, b.colour]))] as unknown as string,
              "fill-opacity": 0.85,
            },
          },
          { id: "borders", type: "line", source: "risk", "source-layer": "district_risk", paint: { "line-color": "#334155", "line-width": 0.8 } },
          {
            id: "grid",
            type: "fill",
            source: "grid",
            "source-layer": "public_grid_500m",
            paint: { "fill-color": "#b91c1c", "fill-opacity": 0.6, "fill-outline-color": "#7f1d1d" },
          },
        ],
      },
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }));
    map.current = m;
    return () => m.remove();
  }, []);

  useEffect(() => {
    const source = map.current?.getSource<maplibregl.VectorTileSource>("risk");
    source?.setTiles([tiles("district_risk", step)]);
  }, [step]);

  return (
    <>
      <div className="mb-2 flex flex-wrap items-center gap-4 text-sm">
        <label>
          Forecast week{" "}
          <select className={input} value={step} onChange={(e) => setStep(Number(e.target.value))}>
            {[1, 2, 3, 4, 5, 6, 7].map((s) => (
              <option key={s} value={s}>
                step {s}
              </option>
            ))}
          </select>
        </label>
        <span>Chance of an unusually high week:</span>
        {BANDS.map((b) => (
          <span key={b.label} className="flex items-center gap-1">
            <span className="inline-block h-3 w-5 border border-slate-500" style={{ background: b.colour }} />
            {b.label}
          </span>
        ))}
        <span className="flex items-center gap-1">
          <span className="inline-block h-3 w-5 bg-red-700/60" /> 5 or more mock reports in 500 m (zoom in)
        </span>
      </div>
      <div ref={box} className="h-[70vh] w-full rounded border border-slate-300" role="region" aria-label="Map of districts and mock report counts" />
    </>
  );
}
