"use client";

import { useState } from "react";
import { useMine, change } from "@/lib/mine";
import type { Dictionary } from "@/lib/i18n";

/** Each thing that holds water: where its ring goes, and its drawing. */
const ITEMS = [
  { x: 300, y: 262, art: <><path d="M246 262h112v15H246z" fill="#e9eef0" /><path className="water" d="M252 262h100v6H252z" /></> },
  { x: 668, y: 392, art: <><path d="M630 344h76v96h-76z" fill="url(#g-tank)" /><ellipse cx="668" cy="344" rx="38" ry="12" fill="#2f3f49" /><ellipse className="water" cx="668" cy="344" rx="31" ry="8" /></> },
  { x: 352, y: 440, art: <><path d="M322 424h60l-9 46h-42z" fill="#e07b45" /><path d="M356 424h26l-9 46h-17z" fill="#b9552a" /><path d="M340 424c-18-30-6-50 10-56 14 10 26 30 10 56z" fill="#2a7a52" /><circle cx="350" cy="372" r="10" fill="#e23d5b" /><ellipse className="water" cx="352" cy="471" rx="40" ry="8" /></> },
  { x: 212, y: 474, art: <><ellipse cx="212" cy="482" rx="56" ry="29" fill="#1d2624" /><ellipse cx="212" cy="474" rx="56" ry="27" fill="#36423f" /><ellipse className="water" cx="212" cy="474" rx="29" ry="12" /></> },
  { x: 560, y: 480, art: <><path d="M530 458h60l-9 52h-42z" fill="#e23d5b" /><path d="M566 458h24l-9 52h-15z" fill="#b3203f" /><ellipse cx="560" cy="458" rx="30" ry="9" fill="#fbd0d8" /><ellipse className="water" cx="560" cy="459" rx="24" ry="6" /></> },
  { x: 440, y: 498, art: <><path d="M402 490a24 22 0 0 0 48 0z" fill="#6b4426" /><ellipse className="water" cx="426" cy="490" rx="20" ry="6" /><path d="M442 502a20 18 0 0 0 40 0z" fill="#56351c" /><ellipse className="water" cx="462" cy="502" rx="16" ry="5" /></> },
];

/** The picture is the checklist: tap everything that can hold water. Starts again each Monday. */
function Garden({ dict, onTap }: { dict: Dictionary; onTap: (i: number) => void }) {
  const t = dict.now;
  const { cleared } = useMine();
  const flip = (i: number) => {
    change({ cleared: cleared.includes(i) ? cleared.filter((x) => x !== i) : [...cleared, i] });
    onTap(i);
  };

  return (
    <div className="garden-box">
      <svg viewBox="0 0 800 560" className="garden" role="group" aria-label={t.garden}>
        <defs>
          <linearGradient id="g-fade" x1="0" x2="1"><stop style={{ stopColor: "var(--sky)" }} /><stop offset="1" style={{ stopColor: "var(--sky)", stopOpacity: 0 }} /></linearGradient>
          <linearGradient id="g-wall" x1="0" x2="1"><stop stopColor="#fff3d6" /><stop offset="1" stopColor="#eccf97" /></linearGradient>
          <linearGradient id="g-tank" x1="0" x2="1"><stop stopColor="#4c5f6b" /><stop offset=".35" stopColor="#7b919d" /><stop offset="1" stopColor="#2f3f49" /></linearGradient>
        </defs>
        <g aria-hidden="true">
          <circle cx="655" cy="92" r="50" fill="#f7b733" />
          <path d="M560 128c-6-34 40-48 58-24 16-22 58-14 56 14 34-6 44 38 10 40H556c-30-2-28-32 4-30z" fill="#fff" opacity=".93" />
          {/* The ground runs on past the frame, so wide screens show no edge. */}
          <path d="M0 330C90 240 170 262 250 226S420 214 520 262s190-30 280 26c260 60 500-30 900 20v250H0z" fill="#7dbfa6" />
          <path d="M0 372c120-70 230-30 340-54s300-30 460 34c300 60 500 0 900 30v178H0z" fill="#4a9474" />
          <path d="M0 412c180-28 520-34 800-6h900v154H0z" fill="#1f5b43" />
          <path d="M0 462c220-34 560-24 800 0h900v98H0z" fill="#c25a35" />
          <path d="M0 512c260-22 540-14 800 4h900v46H0z" fill="#a8432a" />
          <path d="M-2 200h132v362H-2z" fill="url(#g-fade)" />
          <path d="M92 440c-10-110 2-210 34-300l16 6c-28 92-36 188-22 294z" fill="#7a5233" />
          <g fill="#2a7a52">
            <path d="M134 142C90 92 34 100 4 146c46-20 88-16 130-4z" /><path d="M134 142C100 70 60 44 16 52c50 14 86 44 118 90z" />
            <path d="M134 142c-4-70 26-112 76-122-36 34-56 70-76 122z" /><path d="M134 142c36-56 92-66 132-34-50-2-90 10-132 34z" />
          </g>
          <g fill="#1f5b43"><path d="M134 142c50-14 94 12 104 62-34-34-64-50-104-62z" /><path d="M134 142c-50 0-84 36-84 82 24-40 48-64 84-82z" /></g>
          <circle cx="126" cy="154" r="12" fill="#c98a2f" /><circle cx="148" cy="156" r="12" fill="#a56c1f" />
          <path d="M290 262h330v190H290z" fill="url(#g-wall)" /><path d="M560 262h60v190h-60z" fill="#d9b678" />
          <path d="M250 268 330 166h250l82 102z" fill="#c4512f" /><path d="M455 166h125l82 102H455z" fill="#a33d22" />
          <path d="M262 253h388M280 230h352M298 207h315M315 185h280" stroke="#8a2f18" strokeWidth="3" opacity=".55" />
          <path d="M430 318h66v134h-66z" fill="#1f5b43" /><path d="M463 318h33v134h-33z" fill="#17452f" /><circle cx="486" cy="388" r="4" fill="#f7b733" />
          <path d="M322 318h74v64h-74zM359 318v64M322 350h74M528 318h64v64h-64zM560 318v64M528 350h64" fill="#2f6f86" stroke="#fffdf7" strokeWidth="6" />
          <path d="M406 452h114v14H406z" fill="#e8d3a6" />
        </g>
        {ITEMS.map(({ x, y, art }, i) => (
          <g
            key={i}
            className="spot"
            role="checkbox"
            tabIndex={0}
            aria-checked={cleared.includes(i)}
            aria-label={t.items[i]}
            onClick={() => flip(i)}
            onKeyDown={(e) => {
              if (e.key === " " || e.key === "Enter") {
                e.preventDefault();
                flip(i);
              }
            }}
          >
            <title>{t.items[i]}</title>
            {art}
            <circle className="ring" cx={x} cy={y} r="56" />
            <g className="tick">
              <circle cx={x + 40} cy={y - 42} r="19" fill="#f7b733" />
              <path d={`M${x + 31} ${y - 42}l7 7 12-14`} fill="none" stroke="#16302b" strokeWidth="5" />
            </g>
          </g>
        ))}
      </svg>
    </div>
  );
}

/** The checklist: how far it has come, a short tip for the item just tapped, and the picture. */
export function GardenSection({ dict }: { dict: Dictionary }) {
  const t = dict.now;
  const { cleared } = useMine();
  const [last, setLast] = useState<number | null>(null);
  const next = t.items.find((_, i) => !cleared.includes(i));
  const text =
    cleared.length === 0
      ? t.tapStart
      : next
        ? t.tapSome.replace("{n}", String(cleared.length)).replace("{item}", next)
        : t.tapAll;
  return (
    <section className="garden-band" aria-labelledby="garden-title">
      <div className="in">
        <div className="garden-text">
          <h2 className="t2" id="garden-title">{t.gardenTitle}</h2>
          <div className="progress" aria-hidden="true">
            {t.items.map((item, i) => <i key={item} data-on={i < cleared.length ? "" : undefined} />)}
          </div>
          {cleared.length === 0 && <p className="font-semibold">{t.cleared.replace("{n}", "0")}</p>}
          <div aria-live="polite" className="grid gap-2">
            <p>{text}</p>
            {last !== null && <p className="tip"><strong>{t.items[last]}:</strong> {t.tips[last]}</p>}
          </div>
          {cleared.length > 0 && (
            <p>
              <button type="button" className="btn" onClick={() => { change({ cleared: [] }); setLast(null); }}>
                {t.again}
              </button>
            </p>
          )}
        </div>
        <Garden dict={dict} onTap={setLast} />
      </div>
    </section>
  );
}
