"use client";

import { useState } from "react";
import { type District, hasEnded, MEDIAN } from "@/lib/data";
import { type Locale, formatDate, formatNumber, formatShortDate } from "@/lib/i18n";

const W = 640;
const H = 280;
const PAD = { left: 48, right: 12, top: 28, bottom: 36 };
const OFFICIAL_WEEKS = 16;

export interface ForecastText {
  title: string;
  help: string;
  median: string;
  range50: string;
  range80: string;
  range95: string;
  officialLine: string;
  official: string;
  forecast: string;
  weekEnding: string;
  cases: string;
  table: string;
  usual: string;
  estimate: string;
  estimateShort: string;
}

interface Point {
  end: string;
  official?: number | null;
  q?: number[];
  usual?: number | null;
}

function niceMax(value: number): number {
  const power = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return Math.ceil(value / power) * power;
}

/** Official weekly counts, then the forecast with its 50%, 80% and 95% ranges. */
export function ForecastChart({ district, today, locale, text }: { district: District; today: string; locale: Locale; text: ForecastText }) {
  const [hover, setHover] = useState<number | null>(null);
  const points: Point[] = [
    ...district.official.slice(-OFFICIAL_WEEKS).map((o) => ({ end: o.week_end, official: o.cases })),
    ...district.forecast.map((f) => ({ end: f.week_end, q: f.cases, usual: f.usual })),
  ];
  const firstForecast = points.findIndex((p) => p.q);
  const top = niceMax(
    Math.max(...points.map((p) => (p.q ? p.q[6] : (p.official ?? 0)))),
  );
  const x = (i: number) => PAD.left + (i * (W - PAD.left - PAD.right)) / (points.length - 1);
  const y = (v: number) => H - PAD.bottom - (v / top) * (H - PAD.top - PAD.bottom);
  const ticks = [0, top / 4, top / 2, (3 * top) / 4, top];

  const band = (lo: number, hi: number) => {
    const idx = points.map((p, i) => (p.q ? i : -1)).filter((i) => i >= 0);
    const upper = idx.map((i) => `${x(i)},${y(points[i].q![hi])}`);
    const lower = idx.reverse().map((i) => `${x(i)},${y(points[i].q![lo])}`);
    return `M${upper.join("L")}L${lower.join("L")}Z`;
  };
  const officialLine = points
    .map((p, i) => (p.official == null ? null : `${x(i)},${y(p.official)}`))
    .filter(Boolean)
    .join("L");
  const medianLine = points
    .map((p, i) => (p.q ? `${x(i)},${y(p.q[MEDIAN])}` : null))
    .filter(Boolean)
    .join("L");

  const h = hover === null ? null : points[hover];
  const fmt = (v: number) => formatNumber(v, locale);

  return (
    <figure className="m-0">
      <figcaption className="mb-1 text-sm text-ink-2">{text.help}</figcaption>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-auto w-full"
          role="img"
          aria-label={`${text.title}: ${district.name[locale]}`}
          onPointerLeave={() => setHover(null)}
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
              <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--ink-2)" className="tabular">
                {fmt(t)}
              </text>
            </g>
          ))}
          <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} stroke="var(--axis)" />
          {firstForecast > 0 && (
            <>
              <line x1={x(firstForecast) - 6} x2={x(firstForecast) - 6} y1={PAD.top - 14} y2={H - PAD.bottom} stroke="var(--axis)" />
              <text x={x(firstForecast) - 12} y={PAD.top - 16} textAnchor="end" fontSize="11" fill="var(--ink-2)">
                [{text.official}]
              </text>
              <text x={x(firstForecast)} y={PAD.top - 16} fontSize="11" fill="var(--ink-2)">
                [{text.forecast}]
              </text>
            </>
          )}
          <path d={band(0, 6)} fill="var(--series)" opacity={0.16} />
          <path d={band(1, 5)} fill="var(--series)" opacity={0.22} />
          <path d={band(2, 4)} fill="var(--series)" opacity={0.3} />
          <path d={`M${officialLine}`} fill="none" stroke="var(--ink)" strokeWidth={2} />
          <path d={`M${medianLine}`} fill="none" stroke="var(--series)" strokeWidth={2} strokeDasharray="5 4" />
          {points.map((p, i) => (
            <text
              key={p.end}
              x={x(i)}
              y={H - PAD.bottom + 16}
              textAnchor="middle"
              fontSize="10"
              fill="var(--ink-2)"
              className="tabular"
            >
              {(firstForecast - i) % 4 === 0 ? formatShortDate(p.end, locale) : ""}
            </text>
          ))}
          {hover !== null && (
            <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={H - PAD.bottom} stroke="var(--axis)" />
          )}
          {points.map((p, i) => (
            <rect
              key={`hit-${p.end}`}
              x={x(i) - (W - PAD.left - PAD.right) / (points.length - 1) / 2}
              y={PAD.top}
              width={(W - PAD.left - PAD.right) / (points.length - 1)}
              height={H - PAD.top - PAD.bottom}
              fill="transparent"
              onPointerEnter={() => setHover(i)}
            />
          ))}
        </svg>
        {h && hover !== null && (
          <div
            className="pointer-events-none absolute top-6 rounded border border-line bg-surface px-2 py-1 text-xs shadow"
            style={{ left: `${Math.min(70, Math.max(2, (x(hover) / W) * 100))}%` }}
          >
            <div className="font-semibold">
              {text.weekEnding} {formatDate(h.end, locale)}
              {h.q && hasEnded(h.end, today) && ` (${text.estimateShort})`}
            </div>
            {h.q ? (
              <>
                <div>{text.median}: {fmt(h.q[MEDIAN])}</div>
                <div>{text.range80}: {fmt(h.q[1])}–{fmt(h.q[5])}</div>
              </>
            ) : (
              <div>{text.officialLine}: {h.official == null ? "–" : fmt(h.official)}</div>
            )}
          </div>
        )}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
        <li className="flex items-center gap-1"><span aria-hidden="true" className="inline-block h-0.5 w-5 bg-[var(--ink)]" />{text.officialLine}</li>
        <li className="flex items-center gap-1"><span aria-hidden="true" className="inline-block h-0.5 w-5 border-t-2 border-dashed border-[var(--series)]" />{text.median}</li>
        <li className="flex items-center gap-1"><span aria-hidden="true" className="inline-block h-3 w-5 bg-[var(--series)] opacity-60" />{text.range50}</li>
        <li className="flex items-center gap-1"><span aria-hidden="true" className="inline-block h-3 w-5 bg-[var(--series)] opacity-35" />{text.range80}</li>
        <li className="flex items-center gap-1"><span aria-hidden="true" className="inline-block h-3 w-5 bg-[var(--series)] opacity-20" />{text.range95}</li>
      </ul>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer">{text.table}</summary>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={text.table}>
        <table className="tabular mt-2 w-full text-left">
          <thead>
            <tr className="border-b border-line">
              <th className="py-1 pr-2">{text.weekEnding}</th>
              <th className="py-1 pr-2">{text.officialLine}</th>
              <th className="py-1 pr-2">{text.median}</th>
              <th className="py-1 pr-2">{text.range80}</th>
              <th className="py-1 pr-2">{text.range95}</th>
              <th className="py-1">{text.usual}</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.end} className="border-b border-line">
                <td className="py-1 pr-2">
                  {formatDate(p.end, locale)}
                  {p.q && hasEnded(p.end, today) && <span className="block text-xs text-ink-2">{text.estimate}</span>}
                </td>
                <td className="py-1 pr-2">{p.official != null ? fmt(p.official) : ""}</td>
                <td className="py-1 pr-2">{p.q ? fmt(p.q[MEDIAN]) : ""}</td>
                <td className="py-1 pr-2">{p.q ? `${fmt(p.q[1])}–${fmt(p.q[5])}` : ""}</td>
                <td className="py-1 pr-2">{p.q ? `${fmt(p.q[0])}–${fmt(p.q[6])}` : ""}</td>
                <td className="py-1">{p.usual != null ? fmt(p.usual) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </details>
    </figure>
  );
}
