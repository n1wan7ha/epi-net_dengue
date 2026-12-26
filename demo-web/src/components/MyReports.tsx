"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorText, formatDateTime } from "@/lib/api";
import { RoleGate } from "./RoleGate";
import { Alert, Card } from "./ui";

interface Row {
  public_ref: string;
  category: string;
  created_at: string;
  moh_name: string | null;
  status: string;
}

const STATUS: Record<string, string> = {
  NEW: "Submitted",
  VERIFIED: "Checked by the MOH",
  REJECTED: "Checked: no action needed",
  TASKED: "Given to a PHI",
  RESOLVED: "Inspected and resolved",
};

function List() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ reports: Row[] }>("/my-reports")
      .then((r) => setRows(r.reports))
      .catch((e) => setError(errorText(e)));
  }, []);
  if (error) return <Alert kind="error">{error}</Alert>;
  if (!rows) return <p>Loading…</p>;
  if (!rows.length) {
    return (
      <p>
        No reports yet.{" "}
        <Link href="/report/" className="underline">
          Report a site
        </Link>
        .
      </p>
    );
  }
  return (
    <Card>
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b">
            <th className="py-1">Reference</th>
            <th>Sent</th>
            <th>Kind</th>
            <th>MOH area</th>
            <th>Stage</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.public_ref} className="border-b">
              <td className="py-1 font-mono">{r.public_ref}</td>
              <td>{formatDateTime(r.created_at)}</td>
              <td>{r.category}</td>
              <td>{r.moh_name ?? "–"}</td>
              <td>{STATUS[r.status] ?? r.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function MyReports() {
  return <RoleGate roles={["citizen"]}>{() => <List />}</RoleGate>;
}
