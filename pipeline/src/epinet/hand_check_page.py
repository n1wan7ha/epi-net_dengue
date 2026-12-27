"""A local page for filling the hand-check sheet: the bulletin beside its blank cells.

It changes only the `you_read` column of sheet.csv. The reading stays blind (decision 0007):
the page never loads what the program read, and the picture is cut at fixed places, not
where the program found the table. An entry is checked only for being a number, Nil or -.
"""

from __future__ import annotations

import csv
import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pdfplumber

from epinet.hand_check import parse_entry

DPI = 170
# Table 1 stands in the right half of page 1: left, top, right, bottom as shares of the page.
TABLE = (0.52, 0.21, 0.97, 0.93)


def read_sheet(sheet: Path) -> list[dict[str, str]]:
    with sheet.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def cells(sheet: Path) -> list[dict[str, str]]:
    """What the person needs: where to look, and what they typed so far."""
    shown = ("id", "file", "row", "column", "column_heading", "you_read")
    return [{key: row[key] for key in shown} for row in read_sheet(sheet)]


def problem(text: str) -> str | None:
    """Only the form is checked, so nothing hints at the right value."""
    try:
        parse_entry(text)
    except ValueError:
        return "Type a number such as 1,234 or 12*, or Nil, or -"
    return None


def save(sheet: Path, cell_id: str, text: str) -> None:
    """Write one entry. The old file stays whole until the new one is ready."""
    rows = read_sheet(sheet)
    match = [row for row in rows if row["id"] == cell_id]
    if len(match) != 1:
        raise ValueError(f"No cell {cell_id}")
    if wrong := problem(text):
        raise ValueError(wrong)
    match[0]["you_read"] = text.strip()
    new = sheet.with_suffix(".tmp")
    with new.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    new.replace(sheet)


def picture(pdf_path: Path, *, whole: bool) -> bytes:
    with pdfplumber.open(pdf_path) as pdf:
        image = pdf.pages[0].to_image(resolution=DPI).original.convert("RGB")
    if not whole:
        width, height = image.size
        left, top, right, bottom = TABLE
        image = image.crop(
            (int(left * width), int(top * height), int(right * width), int(bottom * height))
        )
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def make_server(folder: Path, port: int) -> HTTPServer:
    """One request at a time: the PDF library must not draw in two threads."""
    sheet = folder / "sheet.csv"
    files = {row["file"] for row in read_sheet(sheet)}
    drawn: dict[tuple[str, bool], bytes] = {}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, code: int, kind: str, body: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def json(self, code: int, content: Any) -> None:
            self.answer(code, "application/json", json.dumps(content).encode())

        def local(self) -> bool:
            """Refuse other websites open in the same browser."""
            here = f"127.0.0.1:{server.server_port}"
            origin = self.headers.get("Origin")
            return self.headers.get("Host") == here and origin in (None, f"http://{here}")

        def do_GET(self) -> None:
            if not self.local():
                return self.json(403, {"error": "Open http://127.0.0.1 on this computer"})
            path, _, query = unquote(self.path).partition("?")
            if path == "/":
                return self.answer(200, "text/html; charset=utf-8", PAGE.encode())
            if path == "/cells":
                return self.json(200, cells(sheet))
            name = path.removeprefix("/page/")
            if name in files:
                key = (name, query == "whole")
                if key not in drawn:
                    drawn[key] = picture(folder / name, whole=key[1])
                return self.answer(200, "image/png", drawn[key])
            return self.json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if not self.local():
                return self.json(403, {"error": "Not allowed"})
            try:
                sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                save(sheet, str(sent["id"]), str(sent["you_read"]))
            except PermissionError:
                return self.json(409, {"error": "Not saved: close sheet.csv in Excel first"})
            except (ValueError, KeyError, TypeError) as error:
                return self.json(422, {"error": str(error)})
            return self.json(200, {"saved": True})

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    return server


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Hand check</title>
<style>
  body { font: 16px system-ui, sans-serif; margin: 0; color: #0f172a; background: #f8fafc; }
  header { position: sticky; top: 0; background: #fff; border-bottom: 1px solid #cbd5e1;
           padding: 8px 16px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
  main { display: grid; grid-template-columns: minmax(0, 1fr) 460px; gap: 16px; padding: 16px; }
  #picture { overflow: auto; height: calc(100vh - 96px); border: 1px solid #94a3b8;
             background: #fff; }
  #picture img { width: 100%; display: block; }
  table { border-collapse: collapse; width: 100%; }
  td, th { text-align: left; padding: 3px 6px; border-bottom: 1px solid #e2e8f0; }
  input { width: 90px; font: inherit; padding: 3px 6px; }
  input:focus { outline: 3px solid #1d4ed8; }
  input.bad { border: 3px solid #b91c1c; background: #fee2e2; }
  tr:focus-within { background: #dbeafe; }
  .error { color: #b91c1c; font-weight: 600; }
  button, select { font: inherit; padding: 4px 10px; }
</style></head><body>
<header>
  <button id="back">Previous</button> <select id="file" aria-label="Bulletin"></select>
  <button id="next">Next</button> <button id="whole">Whole page</button>
  <strong id="count"></strong> <span id="state" role="status"></span>
</header>
<main>
  <div id="picture"><img id="page" alt="Table 1 of the bulletin"></div>
  <div>
    <p>Type each number exactly as printed: <b>1,234</b>, <b>12*</b> with its star,
       <b>Nil</b> or <b>-</b>. Column 1 is the first number after the name.
       Enter goes to the next box. Every entry is saved at once.</p>
    <table><thead><tr><th>Row</th><th>Column</th><th>You read</th></tr></thead>
    <tbody id="cells"></tbody></table>
  </div>
</main>
<script>
const $ = (id) => document.getElementById(id);
let all = [], files = [], at = 0, whole = false;
const blank = (f) => all.filter((c) => c.file === f && !c.you_read).length;
function counts() {
  $("count").textContent = `${all.filter((c) => c.you_read).length} of ${all.length} done`;
  [...$("file").options].forEach((o, i) => {
    o.textContent = files[i] + (blank(files[i]) ? ` (${blank(files[i])} left)` : " \\u2713");
  });
}
async function save(cell, input) {
  const text = input.value.trim();
  input.classList.remove("bad");
  if (text === cell.you_read) return;
  $("state").className = ""; $("state").textContent = "Saving\\u2026";
  let error = "";
  try {
    const body = JSON.stringify({ id: cell.id, you_read: text });
    const r = await fetch("/save", { method: "POST", body });
    if (!r.ok) error = (await r.json()).error;
  } catch { error = "Not saved: the hand-check program has stopped"; }
  if (error) {
    input.classList.add("bad");
    $("state").className = "error";
    $("state").textContent = `${cell.row}, column ${cell.column}: ${error}`;
    return;
  }
  cell.you_read = text; $("state").textContent = "Saved"; counts();
}
function show(i) {
  at = Math.max(0, Math.min(files.length - 1, i));
  $("file").selectedIndex = at;
  $("page").src = `/page/${files[at]}${whole ? "?whole" : ""}`;
  $("cells").replaceChildren(...all.filter((c) => c.file === files[at]).map((cell) => {
    const tr = document.createElement("tr"), input = document.createElement("input");
    for (const text of [cell.row, `${cell.column}: ${cell.column_heading}`]) {
      const td = document.createElement("td"); td.textContent = text; tr.append(td);
    }
    input.value = cell.you_read; input.autocomplete = "off";
    input.setAttribute("aria-label", `${cell.row}, column ${cell.column}`);
    input.onchange = () => save(cell, input);
    input.onkeydown = (e) => {
      if (e.key !== "Enter") return;
      const boxes = [...document.querySelectorAll("#cells input")];
      const next = boxes[boxes.indexOf(input) + 1];
      if (next) { next.focus(); next.select(); } else { input.blur(); $("next").focus(); }
    };
    const td = document.createElement("td"); td.append(input); tr.append(td);
    return tr;
  }));
  const first = [...document.querySelectorAll("#cells input")].find((b) => !b.value);
  if (first) first.focus();
  counts();
}
$("back").onclick = () => show(at - 1);
$("next").onclick = () => show(at + 1);
$("file").onchange = () => show($("file").selectedIndex);
$("whole").onclick = () => {
  whole = !whole; $("whole").textContent = whole ? "Table only" : "Whole page";
  $("page").src = `/page/${files[at]}${whole ? "?whole" : ""}`;
};
fetch("/cells").then((r) => r.json()).then((found) => {
  all = found; files = [...new Set(all.map((c) => c.file))];
  $("file").replaceChildren(...files.map(() => document.createElement("option")));
  const unfinished = files.findIndex((f) => blank(f));
  show(unfinished < 0 ? 0 : unfinished);
});
</script></body></html>
"""
