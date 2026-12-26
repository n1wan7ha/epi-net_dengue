import type { ReactNode } from "react";

export function PageTitle({ title, intro }: { title: string; intro?: ReactNode }) {
  return (
    <div className="mb-4">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {intro && <p className="mt-1 text-slate-700">{intro}</p>}
    </div>
  );
}

export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="mb-4 rounded-lg border border-slate-300 bg-white p-4">
      {title && <h2 className="mb-2 text-lg font-semibold">{title}</h2>}
      {children}
    </section>
  );
}

export function Alert({ kind, children }: { kind: "error" | "ok"; children: ReactNode }) {
  const style = kind === "error" ? "border-red-400 bg-red-50" : "border-green-500 bg-green-50";
  return (
    <p role={kind === "error" ? "alert" : "status"} className={`my-2 rounded border p-2 ${style}`}>
      {children}
    </p>
  );
}

export const input = "rounded border border-slate-400 bg-white px-2 py-1";
export const button =
  "rounded bg-blue-800 px-3 py-1.5 font-medium text-white hover:bg-blue-900 disabled:opacity-50";
export const secondary = "rounded border border-slate-400 bg-white px-3 py-1.5 hover:bg-slate-100";
