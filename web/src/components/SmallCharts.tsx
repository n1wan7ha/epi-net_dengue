"use client";

import { useState } from "react";
import { band, type District } from "@/lib/data";
import { type Locale, formatDate, formatNumber, formatShortDate, formatChance } from "@/lib/i18n";
import { BAND_COLOURS } from "./RiskMap";

interface TableText {
  table: string;
  weekEnding: string;
  cases: string;
  chance: string;
}

const pct = (v: number, locale: Locale, compact = false) => formatChance(v, locale, compact);

/** National weekly totals from the bulletins: one series, so no legend. */
export function NationalChart({
  weeks,
  locale,
  title,
  text,
}: {
  weeks: { end: string; cases: number }[];
  locale: Locale;
  title: string;
  text: TableText;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 640;
  const H = 200;
  const P = { left: 52, right: 12, top: 24, bottom: 28 };
  const max = Math.max(...weeks.map((w) => w.cases));
  const top = Math.ceil(max / 2000) * 2000;
  const x = (i: number) => P.left + (i * (W - P.left - P.right)) / Math.max(weeks.length - 1, 1);
  const y = (v: number) => H - P.bottom - (v / top) * (H - P.top - P.bottom);
  const line = weeks.map((w, i) => `${x(i)},${y(w.cases)}`).join("L");
  const peak = weeks.reduce((best, w, i) => (w.cases > weeks[best].cases ? i : best), 0);
  const last = weeks.length - 1;
  const step = (W - P.left - P.right) / Math.max(weeks.length - 1, 1);
  return (
    <figure className="m-0">
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={title} onPointerLeave={() => setHover(null)}>
          {[0, top / 2, top].map((t) => (
            <g key={t}>
              <line x1={P.left} x2={W - P.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--axis)" : "var(--grid)"} />
              <text x={P.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--ink-2)" className="tabular">
                {formatNumber(t, locale)}
              </text>
            </g>
          ))}
          <path d={`M${line}`} fill="none" stroke="var(--series)" strokeWidth={2} />
          {[peak, last].map((i) => (
            <g key={i}>
              <circle cx={x(i)} cy={y(weeks[i].cases)} r={4} fill="var(--series)" stroke="var(--surface)" strokeWidth={2} />
              <text x={x(i)} y={y(weeks[i].cases) - 8} textAnchor={i === last ? "end" : "middle"} fontSize="11" fill="var(--ink)" className="tabular">
                {formatNumber(weeks[i].cases, locale)}
              </text>
            </g>
          ))}
          {[0, Math.floor(last / 2), last].map((i) => (
            <text key={i} x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === last ? "end" : "middle"} fontSize="10" fill="var(--ink-2)">
              {formatDate(weeks[i].end, locale)}
            </text>
          ))}
          {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={P.top} y2={H - P.bottom} stroke="var(--axis)" />}
          {weeks.map((w, i) => (
            <rect key={w.end} x={x(i) - step / 2} y={P.top} width={step} height={H - P.top - P.bottom} fill="transparent" onPointerEnter={() => setHover(i)} />
          ))}
        </svg>
        {hover !== null && (
          <div
            className="pointer-events-none absolute top-2 rounded border border-line bg-surface px-2 py-1 text-xs shadow"
            style={{ left: `${Math.min(75, Math.max(2, (x(hover) / W) * 100))}%` }}
          >
            {text.weekEnding} {formatDate(weeks[hover].end, locale)}: {formatNumber(weeks[hover].cases, locale)}
          </div>
        )}
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer">{text.table}</summary>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={text.table}>
        <table className="tabular mt-2 w-full text-left">
          <thead>
            <tr className="border-b border-line">
              <th className="py-1 pr-2">{text.weekEnding}</th>
              <th className="py-1">{text.cases}</th>
            </tr>
          </thead>
          <tbody>
            {weeks.map((w) => (
              <tr key={w.end} className="border-b border-line">
                <td className="py-1 pr-2">{formatDate(w.end, locale)}</td>
                <td className="py-1">{formatNumber(w.cases, locale)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </details>
    </figure>
  );
}

/** One district's chance of an outbreak in each forecast week, coloured as on the map. */
export function ChanceChart({ district, locale, title, bands }: { district: District; locale: Locale; title: string; bands: string[] }) {
  const W = 640;
  const H = 180;
  const P = { left: 40, right: 8, top: 20, bottom: 28 };
  const n = district.forecast.length;
  const slot = (W - P.left - P.right) / n;
  const y = (v: number) => H - P.bottom - v * (H - P.top - P.bottom);
  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`${title}: ${district.name[locale]}`}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={P.left} x2={W - P.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--axis)" : "var(--grid)"} />
            <text x={P.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--ink-2)" className="tabular">
              {`${formatNumber(Math.round(t * 100), locale)}%`}
            </text>
          </g>
        ))}
        {district.forecast.map((f, i) => {
          const chance = f.outbreak_chance;
          const level = band(chance);
          const width = Math.min(40, slot * 0.5);
          const x = P.left + i * slot + (slot - width) / 2;
          return (
            <g key={f.week_end}>
              <title>{`${formatDate(f.week_end, locale)}: ${chance === null ? "–" : `${pct(chance, locale)} (${bands[level ?? 0]})`}`}</title>
              {chance !== null && (
                <>
                  <path
                    d={`M${x},${y(0)}V${y(chance) + 4}Q${x},${y(chance)} ${x + 4},${y(chance)}H${x + width - 4}Q${x + width},${y(chance)} ${x + width},${y(chance) + 4}V${y(0)}Z`}
                    fill={BAND_COLOURS[level ?? 0]}
                    stroke={level === 3 ? "var(--band-edge)" : "none"}
                  />
                  <text x={x + width / 2} y={y(chance) - 4} textAnchor="middle" fontSize="11" fill="var(--ink)" className="tabular">
                    {pct(chance, locale, true)}
                  </text>
                </>
              )}
              <text x={x + width / 2} y={H - 10} textAnchor="middle" fontSize="10" fill="var(--ink-2)">
                {formatShortDate(f.week_end, locale)}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

/** All districts ranked by chance in the chosen week: the map as a list. */
export function Ranking({
  districts,
  step,
  locale,
  selected,
  onSelect,
  bands,
  noData,
}: {
  districts: District[];
  step: number;
  locale: Locale;
  selected: string;
  onSelect: (code: string) => void;
  bands: string[];
  noData: string;
}) {
  const rows = districts
    .map((d) => ({ d, chance: d.forecast.find((f) => f.step === step)?.outbreak_chance ?? null }))
    .sort((a, b) => (b.chance ?? -1) - (a.chance ?? -1));
  return (
    <ol className="space-y-1 text-sm">
      {rows.map(({ d, chance }) => {
        const level = band(chance);
        return (
          <li key={d.code}>
            <button
              type="button"
              onClick={() => onSelect(d.code)}
              aria-pressed={d.code === selected}
              className={`grid w-full grid-cols-[minmax(0,8rem)_minmax(0,1fr)_3rem] items-center gap-2 rounded px-1 py-0.5 text-left hover:bg-[var(--grid)] ${d.code === selected ? "font-semibold" : ""}`}
            >
              <span className="truncate">{d.name[locale]}</span>
              <span className="h-2.5 rounded-sm bg-[var(--grid)]" aria-hidden="true">
                <span
                  className="block h-2.5 rounded-sm"
                  style={{ width: `${(chance ?? 0) * 100}%`, background: level === null ? "var(--no-data)" : BAND_COLOURS[level], boxShadow: level === 3 ? "inset 0 0 0 1px var(--band-edge)" : undefined }}
                />
              </span>
              <span className="tabular text-right">{chance === null ? "–" : pct(chance, locale, true)}</span>
              <span className="sr-only">{level === null ? noData : bands[level]}</span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
