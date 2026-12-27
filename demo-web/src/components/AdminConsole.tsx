"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, formatDateTime } from "@/lib/api";
import type { Me } from "@/lib/session";
import { BulletinCheck } from "./BulletinCheck";
import { ModelRegistry } from "./ModelRegistry";
import { RoleGate } from "./RoleGate";
import { Alert, button, Card, input, secondary } from "./ui";

interface Upload {
  document_id: string;
  sha256: string;
  reporting_week: string;
  file_name: string;
  status: string;
  created_at: string;
  size_bytes: number;
  decision: "APPROVED" | "FLAGGED" | null;
}

interface Event {
  at: string;
  action: string;
  target: string;
  actor: string | null;
}

const STATUS: Record<string, string> = {
  QUEUED: "Not read",
  READ: "Read, adds up",
  NEEDS_REVIEW: "⚠ Needs a look",
  FAILED: "⚠ Could not be read",
};

function Console({ me }: { me: Me }) {
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [events, setEvents] = useState<Event[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [week, setWeek] = useState("2026-W51");
  const [open, setOpen] = useState<string | null>(null);
  const [version, setVersion] = useState(0); // goes up when something changed
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const load = useCallback(() => {
    api<{ uploads: Upload[] }>("/uploads").then((r) => setUploads(r.uploads));
    if (me.role === "admin") api<{ events: Event[] }>("/audit").then((r) => setEvents(r.events));
  }, [me.role]);
  useEffect(load, [load]);

  function changed() {
    setVersion((v) => v + 1);
    load();
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!file) return;
    const form = new FormData();
    form.set("pdf_file", file);
    form.set("reporting_week", week);
    setBusy(true);
    try {
      const r = await api<{ duplicate: boolean; document_id: string; status: string }>("/admin/ingest/upload", { method: "POST", body: form });
      setMessage({
        kind: "ok",
        text: r.duplicate ? "This file was already uploaded; nothing new stored." : `Stored. ${STATUS[r.status] ?? r.status}.`,
      });
      setOpen(r.document_id);
      changed();
    } catch (e) {
      setMessage({ kind: "error", text: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Card title="Upload a bulletin">
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
          <label>
            PDF file
            <br />
            <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
          </label>
          <label>
            Reporting week
            <br />
            <input className={input} value={week} onChange={(e) => setWeek(e.target.value)} pattern="\d{4}-W\d{2}" required />
          </label>
          <button className={button} disabled={busy}>
            {busy ? "Reading…" : "Upload and read"}
          </button>
        </form>
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        <p className="mt-2 text-sm text-slate-600">
          Page 1 of a Weekly Dengue Update is read at once, and each column is compared with its printed total. The
          bulletins are public NDCU documents. Demo only: nothing here changes the real forecasts.
        </p>
      </Card>
      {open && <BulletinCheck key={open} id={open} onDecided={changed} onClose={() => setOpen(null)} />}
      <Card title={me.role === "admin" ? "All uploads" : "Your uploads"}>
        {uploads.length ? (
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-1">Uploaded</th>
                <th>Week</th>
                <th>File</th>
                <th>Size</th>
                <th>Fingerprint</th>
                <th>Reading</th>
                <th>Decision</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {uploads.map((u) => (
                <tr key={u.document_id} className="border-b">
                  <td className="py-1">{formatDateTime(u.created_at)}</td>
                  <td>{u.reporting_week}</td>
                  <td>{u.file_name}</td>
                  <td>{Math.round(u.size_bytes / 1024)} KB</td>
                  <td className="font-mono text-xs">{u.sha256.slice(0, 12)}…</td>
                  <td>{STATUS[u.status] ?? u.status}</td>
                  <td>{u.decision ? (u.decision === "APPROVED" ? "Approved" : "⚑ Flagged") : "–"}</td>
                  <td>
                    <button type="button" className={`text-sm ${secondary}`} onClick={() => setOpen(u.document_id)}>
                      Check
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p>None yet.</p>
        )}
      </Card>
      {me.role === "admin" && <ModelRegistry refresh={version} onChanged={changed} />}
      {me.role === "admin" && (
        <Card title="Audit log (newest first)">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-1">When</th>
                <th>Who</th>
                <th>What</th>
                <th>On</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e, i) => (
                <tr key={i} className="border-b">
                  <td className="py-1">{formatDateTime(e.at)}</td>
                  <td>{e.actor ?? "system"}</td>
                  <td>{e.action}</td>
                  <td className="font-mono text-xs">{e.target}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}

export function AdminConsole() {
  return <RoleGate roles={["moh_officer", "admin"]}>{(me) => <Console me={me} />}</RoleGate>;
}
