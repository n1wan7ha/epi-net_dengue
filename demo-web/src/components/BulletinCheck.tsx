"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorText, formatDateTime, post } from "@/lib/api";
import { Alert, button, Card, input, secondary } from "./ui";

// The bulletin check: page 1 of the PDF beside the numbers read from it. Numbers are never
// edited here. An administrator approves the reading, or flags what looks wrong.

type Box = [number, number, number, number]; // left, top, right, bottom in picture pixels

interface Column {
  measure: "weekly" | "cumulative";
  week_end: string;
  check: "ok" | "mismatch" | "unchecked";
  added: number;
  printed: number | null;
}

interface Flag {
  unit: string;
  position: number;
}

interface Reading {
  document_id: string;
  file_name: string;
  reporting_week: string;
  status: string;
  read_method: "text" | "ocr" | null;
  notes: string[];
  columns: Column[];
  rows: { unit: string; values: ({ cases: number; starred: boolean } | null)[] }[];
  reviews: { decision: string; note: string; flags: Flag[]; reviewed_at: string; reviewer: string | null }[];
  may_review: boolean;
}

interface Page {
  image: string;
  width: number;
  height: number;
  boxes: Record<string, Box>;
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const CHECKS = { ok: "Adds up", mismatch: "Does not add up", unchecked: "No total to check" };
const key = (f: Flag) => `${f.unit}|${f.position}`;

/** The page picture. Starts on the table, if we know where it is; the row in use is outlined. */
function PagePicture({ page, row }: { page: Page; row: string | null }) {
  const [whole, setWhole] = useState(false);
  const [zoom, setZoom] = useState(false); // for a scan, where the table's place is not known
  const boxes = Object.values(page.boxes);
  let view: Box = [0, 0, page.width, page.height];
  if (boxes.length && !whole) {
    view = [
      Math.max(0, Math.min(...boxes.map((b) => b[0])) - 20),
      Math.max(0, Math.min(...boxes.map((b) => b[1])) - 130), // the column headings are above
      Math.min(page.width, Math.max(...boxes.map((b) => b[2])) + 20),
      Math.min(page.height, Math.max(...boxes.map((b) => b[3])) + 20),
    ];
  }
  const box = row ? page.boxes[row] : undefined;
  return (
    <div>
      <div className={zoom ? "max-h-[48rem] overflow-auto" : ""} tabIndex={zoom ? 0 : undefined}>
        <svg
          role="img"
          aria-label="Page 1 of the uploaded bulletin"
          viewBox={`${view[0]} ${view[1]} ${view[2] - view[0]} ${view[3] - view[1]}`}
          className={`border border-slate-400 ${zoom ? "w-[220%] max-w-none" : "w-full"}`}
        >
          <image href={page.image} width={page.width} height={page.height} />
          {box && (
            <rect
              x={box[0] - 6}
              y={box[1] - 5}
              width={box[2] - box[0] + 12}
              height={box[3] - box[1] + 10}
              fill="none"
              stroke="#b91c1c"
              strokeWidth={4}
            />
          )}
        </svg>
      </div>
      {boxes.length === 0 && (
        <button type="button" className={`mt-2 text-sm ${secondary}`} onClick={() => setZoom(!zoom)}>
          {zoom ? "Zoom out" : "Zoom in"}
        </button>
      )}
      {boxes.length > 0 && (
        <button type="button" className={`mt-2 text-sm ${secondary}`} onClick={() => setWhole(!whole)}>
          {whole ? "Show the table only" : "Show the whole page"}
        </button>
      )}
    </div>
  );
}

function Numbers({
  reading,
  flags,
  row,
  onRow,
  onFlag,
}: {
  reading: Reading;
  flags: Flag[];
  row: string | null;
  onRow: (unit: string) => void;
  onFlag: (flag: Flag) => void;
}) {
  const flagged = new Set(flags.map(key));
  const doubtful = (c: Column) => (c.check === "ok" ? "" : "bg-amber-100");
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm tabular-nums">
        <thead>
          <tr className="border-b align-bottom">
            <th className="py-1 pr-2 text-left font-medium">District / RDHS</th>
            {reading.columns.map((c, i) => (
              <th key={i} className={`px-1 font-medium ${doubtful(c)}`}>
                {c.measure === "weekly" ? "Week to" : "Year to"}
                <span className="block text-xs font-normal">{DAY.format(new Date(c.week_end))}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {reading.rows.map((r) => (
            <tr
              key={r.unit}
              className={`border-b ${r.unit === row ? "outline outline-2 outline-red-700" : ""}`}
              onMouseEnter={() => onRow(r.unit)}
              onFocus={() => onRow(r.unit)}
            >
              <th className="pr-2 text-left font-normal">{r.unit}</th>
              {r.values.map((v, i) => {
                const on = flagged.has(key({ unit: r.unit, position: i }));
                const shown = v ? `${v.cases.toLocaleString("en")}${v.starred ? "*" : ""}` : "–";
                return (
                  <td key={i} className={`px-1 text-center ${doubtful(reading.columns[i])}`}>
                    {reading.may_review && v ? (
                      <button
                        type="button"
                        aria-pressed={on}
                        aria-label={`${r.unit}, column ${i + 1}: ${shown}. Flag this number`}
                        className={`min-w-10 rounded px-1 ${on ? "bg-red-700 font-semibold text-white" : "hover:bg-slate-200"}`}
                        onClick={() => onFlag({ unit: r.unit, position: i })}
                      >
                        {on && "⚑ "}
                        {shown}
                      </button>
                    ) : (
                      shown
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
        <tfoot onMouseEnter={() => onRow("Total")}>
          <tr>
            <th className="py-1 pr-2 text-left font-medium">Rows added</th>
            {reading.columns.map((c, i) => (
              <td key={i} className={`px-1 text-center font-medium ${doubtful(c)}`}>
                {c.added.toLocaleString("en")}
              </td>
            ))}
          </tr>
          <tr>
            <th className="py-1 pr-2 text-left font-medium">Printed total</th>
            {reading.columns.map((c, i) => (
              <td key={i} className={`px-1 text-center font-medium ${doubtful(c)}`}>
                {c.printed?.toLocaleString("en") ?? "–"}
              </td>
            ))}
          </tr>
          <tr>
            <th className="py-1 pr-2 text-left font-medium">Check</th>
            {reading.columns.map((c, i) => (
              <td key={i} className={`px-1 text-center text-xs ${doubtful(c)} ${c.check === "ok" ? "" : "font-semibold"}`}>
                {c.check !== "ok" && "⚠ "}
                {CHECKS[c.check]}
              </td>
            ))}
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export function BulletinCheck({ id, onDecided, onClose }: { id: string; onDecided: () => void; onClose: () => void }) {
  const [reading, setReading] = useState<Reading | null>(null);
  const [page, setPage] = useState<Page | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [pageProblem, setPageProblem] = useState<string | null>(null);
  const [row, setRow] = useState<string | null>(null);
  const [flags, setFlags] = useState<Flag[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const top = useRef<HTMLDivElement>(null);

  // The parent gives this component a new key for each file, so it always starts empty.
  useEffect(() => {
    let current = true;
    top.current?.scrollIntoView({ behavior: "smooth" });
    api<Reading>(`/uploads/${id}`)
      .then((r) => current && setReading(r))
      .catch((e) => current && setProblem(errorText(e)));
    api<Page>(`/uploads/${id}/page`)
      .then((p) => current && setPage(p))
      .catch((e) => current && setPageProblem(errorText(e)));
    return () => {
      current = false;
    };
  }, [id]);

  function toggle(flag: Flag) {
    setFlags((old) => (old.some((f) => key(f) === key(flag)) ? old.filter((f) => key(f) !== key(flag)) : [...old, flag]));
  }

  async function decide(decision: "APPROVED" | "FLAGGED") {
    setBusy(true);
    setProblem(null);
    try {
      await post(`/uploads/${id}/review`, { decision, note, flags: decision === "FLAGGED" ? flags : [] });
      setReading(await api<Reading>(`/uploads/${id}`));
      setFlags([]);
      setNote("");
      onDecided();
    } catch (e) {
      setProblem(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const readable = reading !== null && reading.rows.length > 0;
  const doubtful = reading?.status === "NEEDS_REVIEW";
  return (
    <div ref={top} className="scroll-mt-14">
      <Card title={`Check a bulletin${reading ? `: ${reading.file_name}` : ""}`}>
        <button type="button" className={`mb-2 text-sm ${secondary}`} onClick={onClose}>
          Close
        </button>
        {!reading && !problem && <p>Loading…</p>}
        {reading && (
          <>
            {reading.status === "READ" && (
              <Alert kind="ok">Every column adds up to its printed total, and the week matches.</Alert>
            )}
            {reading.status === "QUEUED" && <p>This file was uploaded before the demo could read bulletins.</p>}
            {reading.notes.length > 0 && (
              <div className="my-2 rounded border border-amber-500 bg-amber-50 p-2">
                <p className="font-medium">{readable ? "Please look at:" : "No numbers were read:"}</p>
                <ul className="ml-5 list-disc text-sm">
                  {reading.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="grid gap-4 xl:grid-cols-2">
              <div>
                <h3 className="mb-1 font-semibold">The bulletin (page 1)</h3>
                {page ? <PagePicture page={page} row={row} /> : <p>{pageProblem ?? "Drawing the page…"}</p>}
              </div>
              {readable && (
                <div>
                  <h3 className="mb-1 font-semibold">
                    What was read ({reading.read_method === "ocr" ? "from the picture, OCR" : "from the PDF's text"})
                  </h3>
                  <Numbers reading={reading} flags={flags} row={row} onRow={setRow} onFlag={toggle} />
                  <p className="mt-1 text-xs text-slate-600">
                    * marked as revised or footnoted in the bulletin.
                    {reading.may_review && " Press a number to flag it."} Numbers stay as printed; nobody can change them here.
                  </p>
                </div>
              )}
            </div>
            {reading.may_review && reading.status !== "QUEUED" && (
              <div className="mt-4 border-t pt-3">
                <h3 className="font-semibold">Your decision</h3>
                <label className="mt-1 block text-sm">
                  Note{" "}
                  {readable && !doubtful ? "(needed to flag)" : "(needed)"}
                  <textarea
                    className={`mt-1 block w-full ${input}`}
                    rows={2}
                    maxLength={500}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                </label>
                <div className="mt-2 flex flex-wrap gap-2">
                  {readable && (
                    <button
                      type="button"
                      className={button}
                      disabled={busy || flags.length > 0 || (doubtful && !note.trim())}
                      onClick={() => decide("APPROVED")}
                    >
                      Approve: read as printed
                    </button>
                  )}
                  <button type="button" className={secondary} disabled={busy || !note.trim()} onClick={() => decide("FLAGGED")}>
                    Flag{flags.length ? ` ${flags.length} number${flags.length > 1 ? "s" : ""}` : " the bulletin"}
                  </button>
                </div>
              </div>
            )}
            {reading.reviews.length > 0 && (
              <>
                <h3 className="mt-4 font-semibold">Decisions (newest first; the newest counts)</h3>
                <ul className="ml-5 list-disc text-sm">
                  {reading.reviews.map((r) => (
                    <li key={r.reviewed_at}>
                      {formatDateTime(r.reviewed_at)}, {r.reviewer ?? "unknown"}:{" "}
                      <strong>{r.decision === "APPROVED" ? "Approved" : "Flagged"}</strong>
                      {r.note && `. ${r.note}`}
                      {r.flags.length > 0 && ` (${r.flags.map((f) => `${f.unit}, column ${f.position + 1}`).join("; ")})`}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
        {problem && <Alert kind="error">{problem}</Alert>}
      </Card>
    </div>
  );
}
