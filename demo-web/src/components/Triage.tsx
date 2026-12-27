"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, formatDateTime, post } from "@/lib/api";
import type { Me } from "@/lib/session";
import { ForecastPanel } from "./ForecastPanel";
import { IfrcPanel } from "./IfrcPanel";
import { RoleGate } from "./RoleGate";
import { Alert, button, Card, input, secondary } from "./ui";

interface Cluster {
  id: string;
  moh_id: string;
  moh_name: string;
  category: string;
  status: string;
  first_reported_at: string;
  age_hours: number;
  reports: number;
  repeated_photos: number;
  photos: number;
  near_school: string | null;
  lng: number | null;
  lat: number | null;
  task_id: string | null;
  due_at: string | null;
  phi_name: string | null;
  sla: "ON_TIME" | "SUPERVISOR" | "RDHS" | "AUDIT" | null;
}

interface Phi {
  id: string;
  display_name: string;
  moh_id: string;
}

// Words as well as colour, so the level is clear without seeing colour.
const SLA: Record<string, { label: string; style: string }> = {
  ON_TIME: { label: "Under 48 h", style: "bg-green-100 text-green-900" },
  SUPERVISOR: { label: "Over 48 h: supervisor", style: "bg-amber-100 text-amber-900" },
  RDHS: { label: "Over 72 h: RDHS", style: "bg-orange-200 text-orange-950" },
  AUDIT: { label: "Over 96 h: audit list", style: "bg-red-200 text-red-950" },
};

function Board({ me }: { me: Me }) {
  const canAct = me.role === "moh_officer" || me.role === "admin";
  const [show, setShow] = useState<"open" | "all">("open");
  const [clusters, setClusters] = useState<Cluster[] | null>(null);
  const [phis, setPhis] = useState<Phi[]>([]);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const load = useCallback(() => {
    api<{ clusters: Cluster[] }>(`/triage?show=${show}`)
      .then((r) => setClusters(r.clusters))
      .catch((e) => setMessage({ kind: "error", text: errorText(e) }));
  }, [show]);
  useEffect(load, [load]);
  useEffect(() => {
    if (canAct) api<{ phis: Phi[] }>("/phis").then((r) => setPhis(r.phis));
  }, [canAct]);

  async function act(text: string, call: Promise<unknown>) {
    try {
      await call;
      setMessage({ kind: "ok", text });
      load();
    } catch (e) {
      setMessage({ kind: "error", text: errorText(e) });
    }
  }

  const counts = Object.keys(SLA).map((k) => [k, clusters?.filter((c) => c.sla === k).length ?? 0] as const);
  return (
    <>
      <p className="mb-3 text-slate-700">
        {me.display_name}: {me.moh_name ?? me.district ?? "all MOH areas"}.
      </p>
      {me.district_code && <ForecastPanel district={me.district_code} name={me.district ?? ""} />}
      <IfrcPanel />
      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {counts.map(([k, n]) => (
          <div key={k} className={`rounded p-2 ${SLA[k].style}`}>
            <div className="text-2xl font-semibold">{n}</div>
            <div className="text-sm">unchecked, {SLA[k].label.toLowerCase()}</div>
          </div>
        ))}
      </div>
      <Card>
        <div className="mb-2 flex items-center gap-3">
          <label>
            Show{" "}
            <select className={input} value={show} onChange={(e) => setShow(e.target.value as "open" | "all")}>
              <option value="open">open sites</option>
              <option value="all">all sites</option>
            </select>
          </label>
          {clusters && <span className="text-sm text-slate-600">{clusters.length} sites</span>}
        </div>
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        {!clusters ? (
          <p>Loading…</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b">
                  <th className="py-1 pr-2">First report</th>
                  <th className="pr-2">Waiting</th>
                  {me.role !== "moh_officer" && <th className="pr-2">MOH area</th>}
                  <th className="pr-2">Kind</th>
                  <th className="pr-2">Reports</th>
                  <th className="pr-2">Place</th>
                  <th className="pr-2">Status</th>
                  {canAct && <th>Action</th>}
                </tr>
              </thead>
              <tbody>
                {clusters.map((c) => (
                  <tr key={c.id} className="border-b align-top">
                    <td className="py-1 pr-2">{formatDateTime(c.first_reported_at)}</td>
                    <td className="pr-2">
                      {c.sla ? (
                        <span className={`rounded px-1 ${SLA[c.sla].style}`}>{SLA[c.sla].label}</span>
                      ) : (
                        `${Math.round(c.age_hours)} h`
                      )}
                    </td>
                    {me.role !== "moh_officer" && <td className="pr-2">{c.moh_name}</td>}
                    <td className="pr-2">{c.category}</td>
                    <td className="pr-2">
                      {c.reports}
                      {c.repeated_photos > 0 && (
                        <span className="block text-xs">+{c.repeated_photos} same photo sent again</span>
                      )}
                      {c.photos > 0 && <Photos cluster={c.id} count={c.photos} />}
                    </td>
                    <td className="pr-2 font-mono text-xs">
                      {c.lat != null && c.lng != null ? `${c.lat.toFixed(4)}, ${c.lng.toFixed(4)}` : "–"}
                      {c.near_school != null && (
                        <span className="mt-1 block rounded bg-amber-100 px-1 font-sans text-amber-950">
                          School within 200 m{c.near_school ? `: ${c.near_school}` : ""}
                        </span>
                      )}
                    </td>
                    <td className="pr-2">
                      {c.status}
                      {c.phi_name && <span className="block text-xs">to {c.phi_name}, due {formatDateTime(c.due_at)}</span>}
                    </td>
                    {canAct && (
                      <td>
                        <Actions cluster={c} phis={phis.filter((p) => p.moh_id === c.moh_id)} act={act} />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

interface Photo {
  public_ref: string;
  created_at: string;
  copy_of: string | null;
  src: string;
}

function Photos({ cluster, count }: { cluster: string; count: number }) {
  const [photos, setPhotos] = useState<Photo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  function toggle() {
    setOpen(!open);
    if (!photos)
      api<{ photos: Photo[] }>(`/clusters/${cluster}/photos`)
        .then((r) => setPhotos(r.photos))
        .catch((e) => setError(errorText(e)));
  }
  return (
    <div className="mt-1">
      <button type="button" className="text-xs underline" onClick={toggle} aria-expanded={open}>
        {open ? "Hide" : "Show"} {count} photo(s)
      </button>
      {open && (
        <div className="mt-1 w-64">
          {error && <Alert kind="error">{error}</Alert>}
          {!photos && !error && <p className="text-xs">Loading…</p>}
          {photos?.map((p) => (
            <figure key={p.public_ref} className="mb-2">
              {/* eslint-disable-next-line @next/next/no-img-element -- data URL from the API */}
              <img src={p.src} alt={`Photo sent with ${p.public_ref}`} className="w-full rounded border" />
              <figcaption className="text-xs">
                {p.public_ref}, {formatDateTime(p.created_at)}
                {p.copy_of && ` · same photo as ${p.copy_of}`}
              </figcaption>
            </figure>
          ))}
          <p className="text-xs text-slate-600">Faces and number plates were blurred automatically; it can miss some.</p>
        </div>
      )}
    </div>
  );
}

function Actions({
  cluster,
  phis,
  act,
}: {
  cluster: Cluster;
  phis: Phi[];
  act: (text: string, call: Promise<unknown>) => void;
}) {
  const [phi, setPhi] = useState(phis[0]?.id ?? "");
  const [priority, setPriority] = useState(cluster.near_school != null ? "HIGH_NEAR_SCHOOL" : "ROUTINE");
  if (cluster.status !== "NEW" && cluster.status !== "VERIFIED") return null;
  const review = (decision: string) =>
    act(`Site marked ${decision.toLowerCase()}.`, post(`/clusters/${cluster.id}/review`, { decision }));
  return (
    <div className="flex flex-col gap-1">
      {cluster.status === "NEW" && (
        <div className="flex gap-1">
          <button type="button" className={secondary} onClick={() => review("VERIFIED")}>
            Confirm
          </button>
          <button type="button" className={secondary} onClick={() => review("REJECTED")}>
            No action
          </button>
        </div>
      )}
      <div className="flex flex-wrap gap-1">
        <label className="sr-only" htmlFor={`phi-${cluster.id}`}>
          PHI
        </label>
        <select id={`phi-${cluster.id}`} className={input} value={phi} onChange={(e) => setPhi(e.target.value)}>
          {phis.map((p) => (
            <option key={p.id} value={p.id}>
              {p.display_name}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor={`priority-${cluster.id}`}>
          Priority
        </label>
        <select id={`priority-${cluster.id}`} className={input} value={priority} onChange={(e) => setPriority(e.target.value)}>
          <option value="ROUTINE">Routine</option>
          <option value="HIGH">High</option>
          <option value="HIGH_NEAR_SCHOOL">High, near a school</option>
        </select>
        <button
          type="button"
          className={button}
          disabled={!phi}
          onClick={() =>
            act(
              "Task given to the PHI, due in 48 hours.",
              post(`/reports/${cluster.id}/convert-to-task`, { assigned_phi_id: phi, priority, due_hours: 48 }),
            )
          }
        >
          Send PHI
        </button>
      </div>
    </div>
  );
}

export function Triage() {
  return <RoleGate roles={["moh_officer", "rdhs", "admin"]}>{(me) => <Board me={me} />}</RoleGate>;
}
