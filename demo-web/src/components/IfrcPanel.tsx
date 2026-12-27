"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { chance } from "./ForecastPanel";
import { Card } from "./ui";

// The Red Cross early-action protocol for dengue (IFRC sEAP2024LK01) beside EPI-NET.
// Its triggers use reported cases, so they fire after a week's count is out; EPI-NET gives
// the chance of passing the same district line in each of the next weeks.

interface Trigger {
  id: string;
  text: string;
  page: number;
  checked: boolean;
  why_not?: string;
}

interface Week {
  step: number;
  week_end: string;
  cases: [number, number, number]; // 10%, central, 90%
  line: number | null;
  chance: number | null;
}

interface District {
  code: string;
  name: string;
  target: boolean;
  mine: boolean;
  reported: { week_end: string; cases: number | null; line: number | null; met: boolean | null } | null;
  forecast: Week[];
  first_likely: string | null;
}

interface Panel {
  protocol: { title: string; number: string; operation: string; approved: string; lead_time: string; url: string };
  triggers: Trigger[];
  national: {
    line: number;
    reported: { week_end: string; cases: number; complete: boolean; applies: boolean; met: boolean } | null;
    forecast: { step: number; week_end: string; cases: number; complete: boolean; applies: boolean; likely: boolean }[];
  };
  districts: District[];
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const day = (iso: string) => DAY.format(new Date(iso));

function Met({ value }: { value: boolean | null }) {
  if (value == null) return <span>–</span>;
  return value ? (
    <span className="rounded bg-red-100 px-1 font-medium text-red-950">Met</span>
  ) : (
    <span className="rounded bg-slate-100 px-1 text-slate-800">Not met</span>
  );
}

export function IfrcPanel() {
  const [panel, setPanel] = useState<Panel | null>(null);
  useEffect(() => {
    api<Panel>("/ifrc")
      .then(setPanel)
      .catch(() => setPanel(null));
  }, []);
  if (!panel) return null;
  const weeks = panel.districts[0]?.forecast ?? [];
  const nat = panel.national;

  return (
    <Card title="[FORECAST] Red Cross early action (IFRC) compared with EPI-NET">
      <p className="text-sm text-slate-700">
        The{" "}
        <a className="underline" href={panel.protocol.url} rel="noreferrer" target="_blank">
          IFRC {panel.protocol.title}
        </a>{" "}
        ({panel.protocol.number}, approved {day(panel.protocol.approved)} 2025) starts early action when
        reported cases pass its lines. Reported counts arrive about 6 days after a week ends. EPI-NET
        gives the chance of passing the district line in each of the next weeks.
      </p>

      <h3 className="mt-3 font-semibold">The protocol&apos;s triggers (page 8)</h3>
      <ul className="ml-5 list-disc text-sm">
        {panel.triggers.map((t) => (
          <li key={t.id}>
            {t.text}.{" "}
            {t.checked ? (
              <span className="text-slate-600">Checked below.</span>
            ) : (
              <span className="text-slate-600">Not checked: {t.why_not}</span>
            )}
          </li>
        ))}
      </ul>

      <h3 className="mt-3 font-semibold">National: over {nat.line.toLocaleString("en")} cases a week</h3>
      <div className="overflow-x-auto">
        <table className="text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-1 pr-3 text-left font-medium">Week ending</th>
              {nat.reported && <th className="px-2 font-medium">{day(nat.reported.week_end)} (reported)</th>}
              {nat.forecast.map((f) => (
                <th key={f.step} className="px-2 font-medium">
                  {day(f.week_end)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th className="pr-3 text-left font-normal">Cases (forecast: sum of districts&apos; central values)</th>
              {nat.reported && (
                <td className="px-2 text-center">
                  {nat.reported.cases.toLocaleString("en")}
                  {!nat.reported.complete && "*"}
                </td>
              )}
              {nat.forecast.map((f) => (
                <td key={f.step} className="px-2 text-center">
                  about {f.cases.toLocaleString("en")}
                  {!f.complete && "*"}
                </td>
              ))}
            </tr>
            <tr>
              <th className="pr-3 text-left font-normal">Trigger</th>
              {nat.reported && (
                <td className="px-2 text-center">
                  {nat.reported.applies ? <Met value={nat.reported.met} /> : "Not this month"}
                </td>
              )}
              {nat.forecast.map((f) => (
                <td key={f.step} className="px-2 text-center">
                  {!f.applies ? "Not this month" : f.likely ? "Likely" : "Unlikely"}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-600">
        Applies only in weeks ending in May, June, July, December or January. Forecast ranges cannot be
        added across districts, so the national forecast is a rough guide.
        {(nat.reported?.complete === false || nat.forecast.some((f) => !f.complete)) && " * Some districts missing."}
      </p>

      <h3 className="mt-3 font-semibold">Districts: over 1.5 times their average</h3>
      <div className="overflow-x-auto">
        <table className="text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-1 pr-3 text-left font-medium">District</th>
              <th className="px-2 font-medium">Reported</th>
              {weeks.map((w) => (
                <th key={w.step} className="px-2 font-medium">
                  {day(w.week_end)}
                </th>
              ))}
              <th className="pl-2 text-left font-medium">First likely week</th>
            </tr>
          </thead>
          <tbody>
            {panel.districts.map((d) => (
              <tr key={d.code} className="border-b align-top">
                <th className="py-1 pr-3 text-left font-normal">
                  {d.name}
                  {d.mine && <span className="block text-xs text-slate-600">your district</span>}
                  {!d.target && <span className="block text-xs text-slate-600">not an IFRC target</span>}
                </th>
                <td className="px-2 text-center">
                  {d.reported ? (
                    <>
                      <Met value={d.reported.met} />
                      <span className="block text-xs text-slate-600">
                        {d.reported.cases ?? "–"} vs {d.reported.line == null ? "–" : Math.round(d.reported.line)},{" "}
                        {day(d.reported.week_end)}
                      </span>
                    </>
                  ) : (
                    "–"
                  )}
                </td>
                {d.forecast.map((w) => {
                  const likely = w.chance != null && w.chance >= 0.5;
                  return (
                    <td
                      key={w.step}
                      className="px-2 text-center"
                      title={`Most likely ${Math.round(w.cases[1])} cases (80% range ${Math.round(w.cases[0])}–${Math.round(w.cases[2])}); line ${w.line == null ? "–" : Math.round(w.line)}`}
                    >
                      <span className={likely ? "font-semibold" : ""}>{chance(w.chance)}</span>
                      <span className="block text-xs text-slate-600">
                        {Math.round(w.cases[1])} vs {w.line == null ? "–" : Math.round(w.line)}
                      </span>
                    </td>
                  );
                })}
                <td className="pl-2">{d.first_likely ? day(d.first_likely) : "None in 7 weeks"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-xs text-slate-600">
        Forecast cells: the chance that the week passes the line (bold at 50% or more), then the most likely
        cases against the line. The protocol does not say which average it means; EPI-NET uses the mean of
        the same weeks in earlier years (2007 onwards), at least 5 cases. The protocol&apos;s lead time is{" "}
        {panel.protocol.lead_time}.
      </p>
    </Card>
  );
}
