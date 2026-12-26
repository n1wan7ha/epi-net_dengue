"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { errorText, formatDateTime, post } from "@/lib/api";
import { Alert, button, Card, input } from "./ui";

const STAGES = ["Submitted", "Checked by the MOH", "Given to a PHI", "Inspected and resolved"];

interface Found {
  public_ref: string;
  stage: number;
  status: string;
  moh_name: string | null;
  cluster_reporters: number;
  resolution_summary: string | null;
  updated_at: string;
}

export function TrackForm() {
  // Only the reference may come in the address; the private code never does, because
  // addresses are kept in browser history and server logs.
  const [ref, setRef] = useState(useSearchParams().get("ref") ?? "");
  const [token, setToken] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setFound(null);
    try {
      setFound(await post<Found>("/report-tracking/lookup", { public_ref: ref.trim(), private_token: token.trim() || null }));
    } catch (e) {
      setError(errorText(e));
    }
  }

  return (
    <>
      <Card>
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
          <label>
            Reference
            <br />
            <input className={`${input} font-mono`} value={ref} onChange={(e) => setRef(e.target.value)} placeholder="RPT-20261226-0001" required />
          </label>
          <label>
            Private code
            <br />
            <input className={`${input} font-mono`} value={token} onChange={(e) => setToken(e.target.value)} placeholder="tkn_…" type="password" autoComplete="off" />
          </label>
          <button className={button}>Look up</button>
        </form>
        {error && <Alert kind="error">{error}</Alert>}
      </Card>
      {found && (
        <Card title={`Report ${found.public_ref}`}>
          {found.status === "NOT_ACTIONED" ? (
            <p>The MOH checked this place and found nothing that needed action.</p>
          ) : (
            <ol className="grid gap-2 sm:grid-cols-4">
              {STAGES.map((label, i) => {
                const done = i + 1 <= found.stage;
                return (
                  <li key={label} className={`rounded border p-2 ${done ? "border-green-600 bg-green-50" : "border-slate-300 text-slate-500"}`}>
                    <span className="font-semibold">{done ? "✓" : i + 1}</span> {label}
                    <span className="sr-only">{done ? " (done)" : " (not yet)"}</span>
                  </li>
                );
              })}
            </ol>
          )}
          <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-slate-600">MOH area</dt>
            <dd>{found.moh_name ?? "Not routed yet"}</dd>
            <dt className="text-slate-600">People who reported this place</dt>
            <dd>{found.cluster_reporters}</dd>
            {found.resolution_summary && (
              <>
                <dt className="text-slate-600">What was done</dt>
                <dd>{found.resolution_summary}</dd>
              </>
            )}
            <dt className="text-slate-600">Last change</dt>
            <dd>{formatDateTime(found.updated_at)}</dd>
          </dl>
        </Card>
      )}
    </>
  );
}
