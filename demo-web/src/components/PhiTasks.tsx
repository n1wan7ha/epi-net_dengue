"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { api, errorText, formatDateTime, newUuid, post } from "@/lib/api";
import type { Me } from "@/lib/session";
import { RoleGate } from "./RoleGate";
import { Alert, button, Card, input, secondary } from "./ui";

interface Task {
  id: string;
  priority: string;
  due_at: string;
  status: string;
  category: string;
  moh_name: string;
  reports: number;
  lng: number | null;
  lat: number | null;
  inspected_at: string | null;
}

/** One inspection waiting to be sent. Its UUID is made once, here, when it is recorded. */
interface Mutation {
  client_mutation_uuid: string;
  task_id: string;
  inspected_at: string;
  larvicide_bti_g: number;
  wet_containers: number;
  positive_containers: number;
  action_notes: string;
}

function subscribe(changed: () => void): () => void {
  window.addEventListener("online", changed);
  window.addEventListener("offline", changed);
  return () => {
    window.removeEventListener("online", changed);
    window.removeEventListener("offline", changed);
  };
}

interface SyncResult {
  acknowledged_uuids: string[];
  conflicts: { client_mutation_uuid: string; reason: string }[];
}

// The outbox lives in localStorage, so it survives closing the browser.
function useOutbox(user: string) {
  const key = `epinet-outbox-${user}`;
  // This screen only renders in the browser (after sign-in is known), so localStorage exists.
  const [items, setItems] = useState<Mutation[]>(() => JSON.parse(localStorage.getItem(key) ?? "[]"));
  const save = useCallback(
    (next: Mutation[]) => {
      localStorage.setItem(key, JSON.stringify(next));
      setItems(next);
    },
    [key],
  );
  return [items, save] as const;
}

function Tasks({ me }: { me: Me }) {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [outbox, saveOutbox] = useOutbox(me.username ?? "phi");
  const online = useSyncExternalStore(subscribe, () => navigator.onLine, () => true);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const load = useCallback(() => {
    api<{ tasks: Task[] }>("/tasks")
      .then((r) => setTasks(r.tasks))
      .catch((e) => setMessage({ kind: "error", text: errorText(e) }));
  }, []);
  useEffect(load, [load]);

  const send = useCallback(
    async (items: Mutation[]) => {
      if (!items.length) return;
      try {
        const result = await post<SyncResult>("/inspections/sync", { mutations: items });
        const done = new Set([...result.acknowledged_uuids, ...result.conflicts.map((c) => c.client_mutation_uuid)]);
        saveOutbox(items.filter((m) => !done.has(m.client_mutation_uuid)));
        setMessage(
          result.conflicts.length
            ? { kind: "error", text: `Not stored: ${result.conflicts.map((c) => c.reason).join(", ")}` }
            : { kind: "ok", text: `${result.acknowledged_uuids.length} inspection(s) sent.` },
        );
        load();
      } catch (e) {
        // Offline or the server is down: keep everything and try again later.
        setMessage({ kind: "error", text: `Kept on this device: ${errorText(e)}` });
      }
    },
    [load, saveOutbox],
  );

  // When the connection comes back, send whatever is waiting.
  useEffect(() => {
    const retry = () => send(JSON.parse(localStorage.getItem(`epinet-outbox-${me.username}`) ?? "[]"));
    window.addEventListener("online", retry);
    return () => window.removeEventListener("online", retry);
  }, [me.username, send]);

  function record(mutation: Mutation) {
    const next = [...outbox, mutation];
    saveOutbox(next);
    setOpen(null);
    if (navigator.onLine) send(next);
    else setMessage({ kind: "ok", text: "No connection: saved on this device." });
  }

  const waiting = new Set(outbox.map((m) => m.task_id));
  return (
    <>
      <Card>
        <p>
          Connection: <strong>{online ? "online" : "offline"}</strong> · Waiting to send:{" "}
          <strong>{outbox.length}</strong>{" "}
          <button type="button" className={secondary} disabled={!outbox.length} onClick={() => send(outbox)}>
            Send now
          </button>
        </p>
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
      </Card>
      {!tasks ? (
        <p>Loading…</p>
      ) : (
        tasks.map((t) => (
          <Card key={t.id}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-semibold">
                {t.category} · {t.reports} report(s) · {t.priority.replaceAll("_", " ").toLowerCase()}
              </h2>
              <span className="text-sm">
                {t.status === "DONE"
                  ? `Done ${formatDateTime(t.inspected_at)}`
                  : waiting.has(t.id)
                    ? "Recorded, waiting to send"
                    : `Due ${formatDateTime(t.due_at)}`}
              </span>
            </div>
            <p className="text-sm text-slate-700">
              {t.moh_name} · <span className="font-mono">{t.lat?.toFixed(5)}, {t.lng?.toFixed(5)}</span>
            </p>
            {t.status === "ASSIGNED" && !waiting.has(t.id) && (
              open === t.id ? (
                <InspectionForm task={t.id} onSave={record} onCancel={() => setOpen(null)} />
              ) : (
                <button type="button" className={`${button} mt-2`} onClick={() => setOpen(t.id)}>
                  Record inspection
                </button>
              )
            )}
          </Card>
        ))
      )}
    </>
  );
}

function InspectionForm({ task, onSave, onCancel }: { task: string; onSave: (m: Mutation) => void; onCancel: () => void }) {
  const [wet, setWet] = useState(0);
  const [positive, setPositive] = useState(0);
  const [bti, setBti] = useState(0);
  const [notes, setNotes] = useState("");
  return (
    <form
      className="mt-2 grid gap-2 sm:grid-cols-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({
          client_mutation_uuid: newUuid(),
          task_id: task,
          inspected_at: new Date().toISOString(),
          larvicide_bti_g: bti,
          wet_containers: wet,
          positive_containers: positive,
          action_notes: notes,
        });
      }}
    >
      <label>
        Wet containers
        <input className={`${input} w-full`} type="number" min={0} value={wet} onChange={(e) => setWet(Number(e.target.value))} />
      </label>
      <label>
        With larvae
        <input className={`${input} w-full`} type="number" min={0} max={wet} value={positive} onChange={(e) => setPositive(Number(e.target.value))} />
      </label>
      <label>
        Bti larvicide (g)
        <input className={`${input} w-full`} type="number" min={0} value={bti} onChange={(e) => setBti(Number(e.target.value))} />
      </label>
      <label>
        Notes
        <input className={`${input} w-full`} maxLength={500} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </label>
      <div className="flex gap-2 sm:col-span-4">
        <button className={button}>Save</button>
        <button type="button" className={secondary} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function PhiTasks() {
  return <RoleGate roles={["phi"]}>{(me) => <Tasks me={me} />}</RoleGate>;
}
