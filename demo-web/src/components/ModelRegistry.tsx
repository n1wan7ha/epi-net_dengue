"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, formatDateTime, post } from "@/lib/api";
import { Alert, button, Card, input, secondary } from "./ui";

// Champion/Challenger: the scores are real (2025, development period). The database applies
// the gate; this screen shows it and takes the administrator's signature.

interface Version {
  id: string;
  name: string;
  about: string;
  first_week_end: string;
  last_week_end: string;
  wis: number;
  wis_by_h: number[];
  coverage_80: number;
  mae: number;
  champion: boolean;
  was_champion: boolean;
  wis_ok: boolean | null;
  coverage_ok: boolean | null;
  data_ok: boolean | null;
  weeks: number;
  weeks_better: number;
}

interface Registry {
  champion: string;
  open_bulletins: number;
  versions: Version[];
  events: { model_id: string; previous_id: string | null; action: string; note: string; at: string; actor: string | null }[];
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const ACTIONS: Record<string, string> = {
  REGISTERED: "First champion",
  PROMOTED: "Promoted",
  ROLLED_BACK: "Went back to",
};

function Mark({ ok, children }: { ok: boolean; children: React.ReactNode }) {
  return (
    <span className={`whitespace-nowrap rounded px-1 ${ok ? "bg-green-100 text-green-950" : "bg-red-100 text-red-950"}`}>
      {ok ? "✓" : "✗"} {children}
    </span>
  );
}

/** `refresh` changes when a bulletin was uploaded or decided, as that is one of the checks. */
export function ModelRegistry({ refresh, onChanged }: { refresh: number; onChanged: () => void }) {
  const [registry, setRegistry] = useState<Registry | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<Registry>("/models")
      .then(setRegistry)
      .catch((e) => setProblem(errorText(e)));
  }, []);
  useEffect(load, [load, refresh]);

  if (!registry) return <Card title="Forecast models">{problem ? <Alert kind="error">{problem}</Alert> : <p>Loading…</p>}</Card>;

  const names = Object.fromEntries(registry.versions.map((v) => [v.id, v.name]));
  const champion = registry.versions.find((v) => v.champion)!;
  const passes = (v: Version) => Boolean(v.wis_ok && v.coverage_ok && v.data_ok);
  const target = registry.versions.find((v) => v.id === chosen);
  const rollback = target ? !passes(target) : false;

  async function sign() {
    if (!target) return;
    setBusy(true);
    setProblem(null);
    try {
      await post(`/models/${target.id}/champion`, { seen_champion: champion.id, note, rollback });
      setChosen(null);
      setNote("");
      onChanged();
    } catch (e) {
      setProblem(errorText(e));
    } finally {
      load();
      setBusy(false);
    }
  }

  return (
    <Card title="Forecast models: champion and challengers">
      <p className="text-sm text-slate-700">
        The champion is the model in use. A challenger may replace it only if it passes three checks and an administrator
        signs. Scores are real: all 25 districts, 1 to 5 weeks ahead, {champion.weeks} weeks ending{" "}
        {DAY.format(new Date(champion.first_week_end))} to {DAY.format(new Date(champion.last_week_end))}.
      </p>
      <p className="my-2 rounded border border-amber-500 bg-amber-50 p-2 text-sm">
        Demo only: promoting a model here changes this list and nothing else. The public forecast keeps the model fixed in
        the study&apos;s analysis plan. 2026 is not scored here, because it is kept sealed for the final test.
      </p>
      <ul className="ml-5 list-disc text-sm">
        <li>
          <strong>Error:</strong> its error (WIS, lower is better) is no higher than the champion&apos;s.
        </li>
        <li>
          <strong>Honest ranges:</strong> its 80% range held the real count 75% to 85% of the time.
        </li>
        <li>
          <strong>Clean data:</strong>{" "}
          {registry.open_bulletins === 0
            ? "every doubtful bulletin has a decision. "
            : `${registry.open_bulletins} doubtful bulletin${registry.open_bulletins > 1 ? "s wait" : " waits"} for a decision above. `}
          <Mark ok={registry.open_bulletins === 0}>{registry.open_bulletins === 0 ? "passed" : "blocks every promotion"}</Mark>
        </li>
      </ul>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b align-bottom">
              <th className="py-1 pr-2">Model</th>
              <th className="px-2">Error (WIS)</th>
              <th className="px-2">Against champion</th>
              <th className="px-2">80% range held</th>
              <th className="px-2">Weeks better</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {registry.versions.map((v) => {
              const change = v.wis / champion.wis - 1;
              return (
                <tr key={v.id} className={`border-b align-top ${v.champion ? "bg-blue-50" : ""}`}>
                  <th className="py-1 pr-2 font-medium">
                    {v.name}
                    <span className="block text-xs font-normal text-slate-600">{v.about}</span>
                  </th>
                  <td className="px-2" title={`1 to 5 weeks ahead: ${v.wis_by_h.map((w) => w.toFixed(2)).join(", ")}`}>
                    {v.wis.toFixed(3)}
                  </td>
                  <td className="px-2">
                    {v.champion ? "–" : <Mark ok={Boolean(v.wis_ok)}>{`${change > 0 ? "+" : "−"}${Math.abs(change * 100).toFixed(1)}%`}</Mark>}
                  </td>
                  <td className="px-2">
                    {v.champion ? `${(v.coverage_80 * 100).toFixed(1)}%` : <Mark ok={Boolean(v.coverage_ok)}>{(v.coverage_80 * 100).toFixed(1)}%</Mark>}
                  </td>
                  <td className="px-2">{v.champion ? "–" : `${v.weeks_better} of ${v.weeks}`}</td>
                  <td className="py-1 text-right">
                    {v.champion ? (
                      <strong>★ Champion</strong>
                    ) : passes(v) ? (
                      <button type="button" className={`text-sm ${secondary}`} onClick={() => setChosen(v.id)}>
                        Promote…
                      </button>
                    ) : v.was_champion ? (
                      <button type="button" className={`text-sm ${secondary}`} onClick={() => setChosen(v.id)}>
                        Go back to this…
                      </button>
                    ) : (
                      <span className="text-slate-600">Not allowed</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-xs text-slate-600">
        A small difference over one year can be chance; the checks ask only that a challenger is not worse.
      </p>
      {target && !target.champion && (
        <div className="mt-3 rounded border border-slate-400 p-3">
          <h3 className="font-semibold">
            {rollback ? "Go back to" : "Promote"} {target.name}, replacing {champion.name}
          </h3>
          {rollback && <p className="text-sm">It was the champion before, so the checks are not asked again.</p>}
          <label className="mt-1 block text-sm">
            Reason (needed; it is kept with your name)
            <textarea className={`mt-1 block w-full ${input}`} rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="mt-2 flex gap-2">
            <button type="button" className={button} disabled={busy || !note.trim()} onClick={sign}>
              Sign and {rollback ? "go back" : "promote"}
            </button>
            <button type="button" className={secondary} onClick={() => setChosen(null)}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {problem && <Alert kind="error">{problem}</Alert>}
      <h3 className="mt-4 font-semibold">History (newest first)</h3>
      <ul className="ml-5 list-disc text-sm">
        {registry.events.map((e, i) => (
          <li key={i}>
            {formatDateTime(e.at)}, {e.actor ?? "system"}: {ACTIONS[e.action]} <strong>{names[e.model_id]}</strong>
            {e.previous_id && ` (replaced ${names[e.previous_id]})`}. {e.note}
          </li>
        ))}
      </ul>
    </Card>
  );
}
