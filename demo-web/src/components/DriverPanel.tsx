"use client";

import { useState } from "react";

// What pushed the real forecast up or down: SHAP parts of the main model, by input group
// (`epinet drivers`). Parts are on the forecast's log scale, so each is shown as "about
// N% higher or lower"; they add up to the forecast's change from the last 4 weeks.

export interface Drivers {
  expected: number;
  predicted: number;
  groups: Record<string, number>;
  filled: string[];
}

export interface DriverWeek {
  step: number;
  week_end: string;
  drivers: Drivers | null;
}

const NAMES: Record<string, string> = {
  "own cases": "Recent cases in this district",
  "neighbours' cases": "Cases in neighbouring districts",
  "rain (ERA5-Land)": "Rain (ERA5-Land)",
  "rain (CHIRPS)": "Rain (CHIRPS satellite)",
  temperature: "Temperature",
  humidity: "Humidity",
  "population density": "Population density",
  "time of year": "Time of year",
};

// Diverging pair of the chart palette: red pushes the forecast up, blue pushes it down.
const UP = "#ec4647";
const DOWN = "#257de0";

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

/** exp(part) - 1, as a signed whole percent: "+12%", "−8%", "0%". */
export function percent(part: number): string {
  const value = Math.round((Math.exp(part) - 1) * 100);
  if (value === 0) return "0%";
  return value > 0 ? `+${value}%` : `−${Math.abs(value)}%`;
}

function Bar({ part, widest }: { part: number; widest: number }) {
  const share = widest > 0 ? Math.min(Math.abs(part) / widest, 1) : 0;
  return (
    <div className="relative h-4 w-40" aria-hidden="true">
      <div className="absolute inset-y-0 left-1/2 w-px bg-slate-400" />
      <div
        className="absolute inset-y-0.5 rounded-sm"
        style={{
          background: part >= 0 ? UP : DOWN,
          width: `${share * 50}%`,
          left: part >= 0 ? "50%" : `${50 - share * 50}%`,
          minWidth: part !== 0 ? 2 : 0,
        }}
      />
    </div>
  );
}

export function DriverPanel({ weeks }: { weeks: DriverWeek[] }) {
  const explained = weeks.filter((w) => w.drivers);
  const [step, setStep] = useState(explained[0]?.step ?? 1);
  const week = explained.find((w) => w.step === step) ?? explained[0];
  if (!week?.drivers) return null;
  const d = week.drivers;
  const rows = Object.entries(d.groups).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const widest = Math.max(...rows.map(([, v]) => Math.abs(v)), Math.abs(d.expected));

  return (
    <div className="mt-4 border-t pt-3">
      <h3 className="font-semibold">What pushed this forecast up or down</h3>
      <p className="text-sm text-slate-700">
        The model forecasts the change from the last 4 weeks&apos; average. Each line is how much one
        kind of input moved the central forecast (SHAP values). They add up to the total.
      </p>
      <div className="my-2 flex flex-wrap gap-1" role="group" aria-label="Forecast week">
        {explained.map((w) => (
          <button
            key={w.step}
            type="button"
            aria-pressed={w.step === week.step}
            onClick={() => setStep(w.step)}
            className={`rounded border px-2 py-0.5 text-sm ${
              w.step === week.step ? "border-blue-800 bg-blue-800 text-white" : "border-slate-400 bg-white"
            }`}
          >
            {DAY.format(new Date(w.week_end))}
          </button>
        ))}
      </div>
      <table className="text-sm">
        <caption className="sr-only">
          Inputs that moved the forecast for the week ending {DAY.format(new Date(week.week_end))}, largest first
        </caption>
        <thead>
          <tr className="border-b text-left">
            <th className="py-1 pr-3 font-medium">Input</th>
            <th className="px-2 font-medium">
              <span className="sr-only">Bar: </span>
              <span className="inline-flex w-40 justify-between font-normal">
                <span>
                  <span className="mr-1 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: DOWN }} />
                  lower
                </span>
                <span>
                  higher
                  <span className="ml-1 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: UP }} />
                </span>
              </span>
            </th>
            <th className="pl-2 text-right font-medium">Effect</th>
          </tr>
        </thead>
        <tbody>
          <tr title={`Average change over all forecasts: ${d.expected.toFixed(3)} on the log scale`}>
            <td className="py-0.5 pr-3 text-slate-700">Starting point: the average forecast</td>
            <td className="px-2">
              <Bar part={d.expected} widest={widest} />
            </td>
            <td className="pl-2 text-right tabular-nums">{percent(d.expected)}</td>
          </tr>
          {rows.map(([group, part]) => {
            const filled = d.filled.includes(group);
            return (
              <tr key={group} title={`${part.toFixed(3)} on the log scale`}>
                <td className="py-0.5 pr-3">
                  {NAMES[group] ?? group}
                  {filled && <sup aria-label="not yet published">*</sup>}
                </td>
                <td className="px-2">
                  <Bar part={part} widest={widest} />
                </td>
                <td className="pl-2 text-right tabular-nums">{percent(part)}</td>
              </tr>
            );
          })}
          <tr className="border-t font-semibold">
            <td className="py-1 pr-3">This forecast, against the last 4 weeks</td>
            <td />
            <td className="pl-2 text-right tabular-nums">{percent(d.predicted)}</td>
          </tr>
        </tbody>
      </table>
      <p className="mt-2 text-xs text-slate-600">
        Percentages are approximate: the parts add up on a log scale, so they multiply rather than add.
        {d.filled.length > 0 &&
          " * Some of this input was not yet published when the forecast was made (weather data arrive about 9 days late), so the model used a typical value for it."}{" "}
        SHAP explains the model, not the cause of dengue: an input can matter here because it travels with
        something else.
      </p>
    </div>
  );
}
