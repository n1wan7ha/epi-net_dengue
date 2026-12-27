"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { type Drivers, DriverPanel } from "./DriverPanel";
import { Card } from "./ui";

interface Week {
  step: number;
  week_end: string;
  cases: number[];
  outbreak_chance: number | null;
  usual: number | null;
  drivers: Drivers | null;
}

// As on the public site: never 0% or 100%, and rounded down so it matches the bands.
export function chance(value: number | null): string {
  if (value == null) return "–";
  if (value >= 0.975) return ">97%";
  if (value < 0.03) return "<3%";
  return `${Math.floor(value * 100)}%`;
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

/** The real public forecast for the officer's district: the same numbers as the public site. */
export function ForecastPanel({ district, name }: { district: string; name: string }) {
  const [weeks, setWeeks] = useState<Week[] | null>(null);
  useEffect(() => {
    api<{ series: Week[] }>(`/forecasts?district_id=${district}`)
      .then((r) => setWeeks(r.series))
      .catch(() => setWeeks([]));
  }, [district]);
  if (!weeks?.length) return null;
  return (
    <Card title={`[FORECAST] ${name}: real public forecast, weekly cases`}>
      <div className="overflow-x-auto">
        <table className="text-sm">
          <thead>
            <tr>
              <th className="pr-3 text-left">Week ending</th>
              {weeks.map((w) => (
                <th key={w.step} className="px-2">
                  {DAY.format(new Date(w.week_end))}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th className="pr-3 text-left font-normal">Most likely (80% range)</th>
              {weeks.map((w) => (
                <td key={w.step} className="px-2 text-center">
                  {Math.round(w.cases[3])}
                  <span className="block text-xs text-slate-600">
                    {Math.round(w.cases[1])}–{Math.round(w.cases[5])}
                  </span>
                </td>
              ))}
            </tr>
            <tr>
              <th className="pr-3 text-left font-normal">Usual at this time of year (up to)</th>
              {weeks.map((w) => (
                <td key={w.step} className="px-2 text-center">
                  {w.usual == null ? "–" : Math.round(w.usual)}
                </td>
              ))}
            </tr>
            <tr>
              <th className="pr-3 text-left font-normal">Chance of an unusually high week</th>
              {weeks.map((w) => (
                <td key={w.step} className="px-2 text-center">
                  {chance(w.outbreak_chance)}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <DriverPanel weeks={weeks} />
    </Card>
  );
}
