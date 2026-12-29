"use client";

import { useState } from "react";
import { DRIVERS_URL, type Drivers, type DriversFile, load } from "@/lib/data";
import { type Dictionary, type Locale, formatNumber } from "@/lib/i18n";

type Reason = "own" | "near" | "weather" | "season" | "place";

/** The model's input groups, put together under names that everybody knows. */
const REASONS: Record<Reason, string[]> = {
  own: ["own cases"],
  near: ["neighbours' cases"],
  weather: ["rain (ERA5-Land)", "rain (CHIRPS)", "temperature", "humidity"],
  season: ["time of year"],
  place: ["population density"],
};

/** exp(part) - 1 as a signed whole percent. The parts add up on a log scale. */
function percent(part: number, locale: Locale): string {
  const value = Math.round((Math.exp(part) - 1) * 100);
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${formatNumber(Math.abs(value), locale)}%`;
}

/** What moved the chosen week's forecast up or down. The file is loaded only when somebody opens this. */
export function Why({ code, step, issued, locale, dict }: { code: string; step: number; issued: string; locale: Locale; dict: Dictionary }) {
  const t = dict.why;
  const [file, setFile] = useState<DriversFile | null>(null);
  const [asked, setAsked] = useState(false);
  const [failed, setFailed] = useState(false);

  function open(isOpen: boolean) {
    setAsked(isOpen);
    if (!isOpen || file) return;
    setFailed(false);
    load<DriversFile>([DRIVERS_URL, "/data/drivers.json"]).then(setFile, () => setFailed(true));
  }

  // Never explain this week's forecast with last week's reasons.
  const same = file !== null && Date.parse(file.issued) === Date.parse(issued);
  const week = same ? file.steps.find((s) => s.step === step) : undefined;
  const drivers = week?.districts.find((d) => d.code === code);
  return (
    <details className="border-t pt-2" style={{ borderColor: "var(--ink)" }} onToggle={(e) => open(e.currentTarget.open)}>
      <summary className="min-h-8 cursor-pointer font-semibold">{t.title}</summary>
      {week && drivers ? (
        <Reasons expected={week.expected} drivers={drivers} locale={locale} dict={dict} />
      ) : (
        <p aria-live="polite" className="mt-1">{failed || file ? t.none : asked && dict.home.loading}</p>
      )}
    </details>
  );
}

function Reasons({ expected, drivers, locale, dict }: { expected: number; drivers: Drivers; locale: Locale; dict: Dictionary }) {
  const t = dict.why;
  const rows = (Object.keys(REASONS) as Reason[])
    .map((key) => ({
      name: t[key],
      part: REASONS[key].reduce((sum, group) => sum + (drivers.groups[group] ?? 0), 0),
      filled: REASONS[key].some((group) => drivers.filled.includes(group)),
    }))
    .sort((a, b) => Math.abs(b.part) - Math.abs(a.part));
  const all = [...rows, { name: t.start, part: expected, filled: false }];
  const widest = Math.max(...all.map((r) => Math.abs(r.part)), 0.01);
  return (
    <div className="mt-1 grid gap-2">
      <p>{t.intro}</p>
      <table className="why">
        <caption className="sr-only">{t.title}</caption>
        <tbody>
          {all.map(({ name, part, filled }) => (
            <tr key={name}>
              <th scope="row">{name}{filled && " *"}</th>
              <td aria-hidden="true">
                <span className="why-bar" style={{ width: `${(Math.abs(part) / widest) * 50}%`, [part < 0 ? "right" : "left"]: "50%", background: part < 0 ? "var(--down)" : "var(--up)" }} />
              </td>
              <td className="tabular">{percent(part, locale)}</td>
            </tr>
          ))}
          <tr className="why-total">
            <th scope="row" colSpan={2}>{t.total}</th>
            <td className="tabular">{percent(drivers.predicted, locale)}</td>
          </tr>
        </tbody>
      </table>
      <p>{t.compare}</p>
      <p className="soft">{rows.some((r) => r.filled) && `${t.filled} `}{t.cause}</p>
    </div>
  );
}
