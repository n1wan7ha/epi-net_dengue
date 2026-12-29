"use client";

import { useEffect, useState } from "react";
import { load, WEATHER_URL, type WeatherFile } from "@/lib/data";
import { type Dictionary, type Locale, formatDate, formatNumber, formatShortDate } from "@/lib/i18n";

/** Recent rain and temperature of one district beside a usual year. Nothing is shown until the file is there. */
export function WeatherCharts({ code, place, locale, dict }: { code: string; place: string; locale: Locale; dict: Dictionary }) {
  const t = dict.climate;
  const [file, setFile] = useState<WeatherFile | null>(null);
  useEffect(() => {
    load<WeatherFile>([WEATHER_URL, "/data/weather.json"]).then(setFile, () => undefined);
  }, []);
  const d = file?.districts.find((x) => x.code === code);
  if (!file || !d) return null;
  const usual = t.usual.replace("{from}", String(file.usual_years[0])).replace("{to}", String(file.usual_years[1]));
  const ends = file.week_ends;
  return (
    <section className="rounded-lg border border-line bg-surface p-4">
      <h2 className="mb-1 font-semibold">{t.title}: {place}</h2>
      <p className="mb-3 text-sm">{t.note}</p>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel bars title={t.rain} place={place} ends={ends} values={d.rain_mm} usual={d.rain_usual_mm} names={[t.measured, usual]} locale={locale} />
        <Panel title={t.temp} place={place} ends={ends} values={d.temp_c} usual={d.temp_usual_c} names={[t.measured, usual]} locale={locale} />
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer">{dict.home.table}</summary>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={dict.home.table}>
          <table className="tabular mt-2 w-full text-left">
            <thead>
              <tr className="border-b border-line align-bottom">
                {[dict.home.weekEnding, t.rain, usual, t.temp, usual].map((head, i) => <th key={i} className="py-1 pr-3">{head}</th>)}
              </tr>
            </thead>
            <tbody>
              {ends.map((end, i) => (
                <tr key={end} className="border-b border-line">
                  <td className="py-1 pr-3">{formatDate(end, locale)}</td>
                  {[d.rain_mm, d.rain_usual_mm, d.temp_c, d.temp_usual_c].map((column, k) => (
                    <td key={k} className="py-1 pr-3">{formatNumber(column[i], locale, k < 2 ? 0 : 1)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <p className="mt-2 text-xs text-ink-2">{t.source}</p>
    </section>
  );
}

const W = 420;
const H = 200;
const P = { left: 40, right: 8, top: 12, bottom: 26 };

/** Round steps (1, 2 or 5 times a power of ten) that cover the values with about four lines. */
function scale(low: number, high: number): number[] {
  const rough = Math.max(high - low, 1) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough)!;
  const first = Math.floor(low / step);
  const last = Math.ceil(high / step);
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
}

function Panel({ bars = false, title, place, ends, values, usual, names, locale }: { bars?: boolean; title: string; place: string; ends: string[]; values: number[]; usual: number[]; names: [string, string]; locale: Locale }) {
  const [at, setAt] = useState<number | null>(null);
  const both = [...values, ...usual];
  // Bars must start at zero. A temperature line need not.
  const ticks = scale(bars ? 0 : Math.min(...both), Math.max(...both));
  const [low, high] = [ticks[0], ticks[ticks.length - 1]];
  const slot = (W - P.left - P.right) / ends.length;
  const x = (i: number) => P.left + (i + 0.5) * slot;
  const y = (v: number) => H - P.bottom - ((v - low) / (high - low)) * (H - P.top - P.bottom);
  const path = (list: number[]) => `M${list.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("L")}`;
  // A weekly temperature moves by only a degree or two, so it needs a decimal place.
  const n = (v: number) => formatNumber(v, locale, bars ? 0 : 1);
  const labels = [0, Math.round((ends.length - 1) / 3), Math.round((2 * (ends.length - 1)) / 3), ends.length - 1];
  return (
    <figure className="m-0 min-w-0">
      <figcaption className="text-sm font-medium">{title}</figcaption>
      <div className="mb-1 mt-1 flex flex-wrap gap-x-4 text-xs text-ink-2">
        <span className="flex items-center gap-1.5">
          <svg width="18" height="10" aria-hidden="true">{bars ? <rect x="5" width="8" height="10" rx="2" fill="var(--series)" /> : <path d="M0 5h18" stroke="var(--series)" strokeWidth="2" />}</svg>
          {names[0]}
        </span>
        <span className="flex items-center gap-1.5">
          <svg width="18" height="10" aria-hidden="true"><path d="M0 5h18" stroke="var(--ink)" strokeWidth="2" strokeDasharray="4 3" /></svg>
          {names[1]}
        </span>
      </div>
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`${title}: ${place}`} onPointerLeave={() => setAt(null)}>
          {ticks.map((v) => (
            <g key={v}>
              <line x1={P.left} x2={W - P.right} y1={y(v)} y2={y(v)} stroke={v === low ? "var(--axis)" : "var(--grid)"} />
              <text x={P.left - 6} y={y(v) + 4} textAnchor="end" fontSize="12" fill="var(--ink-2)" className="tabular">{n(v)}</text>
            </g>
          ))}
          {at !== null && <rect x={x(at) - slot / 2} y={P.top} width={slot} height={H - P.top - P.bottom} fill="var(--grid)" />}
          {bars ? (
            values.map((v, i) => v > 0 && <rect key={ends[i]} x={x(i) - slot / 2 + 1} width={slot - 2} y={y(v)} height={y(0) - y(v)} rx={Math.min(2, (y(0) - y(v)) / 2)} fill="var(--series)" />)
          ) : (
            <path d={path(values)} fill="none" stroke="var(--series)" strokeWidth={2} strokeLinejoin="round" />
          )}
          <path d={path(usual)} fill="none" stroke="var(--ink)" strokeWidth={2} strokeDasharray="4 3" strokeLinejoin="round" />
          {labels.map((i) => (
            <text key={i} x={i === 0 ? P.left : i === ends.length - 1 ? W - P.right : x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === ends.length - 1 ? "end" : "middle"} fontSize="12" fill="var(--ink-2)">
              {formatShortDate(ends[i], locale)}
            </text>
          ))}
          {ends.map((end, i) => (
            <rect key={end} x={x(i) - slot / 2} y={0} width={slot} height={H} fill="transparent" onPointerEnter={() => setAt(i)} />
          ))}
        </svg>
        {at !== null && (
          <div className="pointer-events-none absolute top-1 rounded border border-line bg-surface px-2 py-1 text-xs shadow" style={at < ends.length / 2 ? { left: `${((x(at) + slot) / W) * 100}%` } : { right: `${((W - x(at) + slot) / W) * 100}%` }}>
            <strong>{formatDate(ends[at], locale)}</strong><br />{names[0]}: {n(values[at])}<br />{names[1]}: {n(usual[at])}
          </div>
        )}
      </div>
    </figure>
  );
}
