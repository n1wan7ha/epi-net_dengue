"use client";

import { useState } from "react";
import { band, type District, type SiteData } from "@/lib/data";
import type { Dictionary, Locale } from "@/lib/i18n";
import { levelStyle } from "@/lib/level";
import { change, type Kind, KINDS, useMine } from "@/lib/mine";
import { DistrictOptions } from "./Home";

/** The visitor's own places side by side, for the week chosen above. Saved in this browser only. */
export function MyPlaces({ data, home, shown, onShow, step, locale, dict }: { data: SiteData; home: District; shown: District; onShow: (d: District) => void; step: number; locale: Locale; dict: Dictionary }) {
  const t = dict.places;
  const { places } = useMine();
  const [kind, setKind] = useState<Kind>("work");
  const [code, setCode] = useState("");
  const byCode = new Map(data.districts.map((d) => [d.code, d]));

  const levelOf = (district: District) => {
    const level = band(district.forecast.find((f) => f.step === step)?.outbreak_chance);
    return <span className="level" style={levelStyle(level)}>{level === null ? dict.home.noData : dict.now.levels[level]}</span>;
  };

  const name = (d: District) =>
    d.code === shown.code ? (
      <><strong>{d.name[locale]}</strong> <span className="soft">({t.showing})</span></>
    ) : (
      <button type="button" className="font-bold underline underline-offset-4" aria-label={t.show.replace("{place}", d.name[locale])} onClick={() => onShow(d)}>{d.name[locale]}</button>
    );

  return (
    <div>
      <h2 className="t2">{t.title}</h2>
      <p className="soft mt-1">{t.private}</p>
      <ul className="mt-2">
        <li className="place-row">
          <div>
            {name(home)}
            <br />
            <span className="soft">{dict.home.mine.title}</span>
          </div>
          {levelOf(home)}
          <span />
        </li>
        {places.map((p, i) => {
          const district = byCode.get(p.code);
          if (!district) return null;
          return (
            <li key={`${p.kind}-${p.code}-${i}`} className="place-row">
              <div>
                {name(district)}
                <br />
                <span className="soft">{t.kinds[p.kind]}</span>
              </div>
              {levelOf(district)}
              <button type="button" className="btn" aria-label={t.removeOne.replace("{place}", district.name[locale])} onClick={() => change({ places: places.filter((_, j) => j !== i) })}>{t.remove}</button>
            </li>
          );
        })}
      </ul>
      {places.length === 0 && <p className="mt-3">{t.empty}</p>}
      <form
        className="add-row"
        onSubmit={(e) => {
          e.preventDefault();
          if (code) change({ places: [...places, { kind, code }] });
          setCode("");
        }}
      >
        <select id="kind" className="field" aria-label={t.kind} value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          {KINDS.map((k) => <option key={k} value={k}>{t.kinds[k]}</option>)}
        </select>
        <select id="place" className="field" aria-label={dict.home.chooseDistrict} value={code} onChange={(e) => setCode(e.target.value)} required>
          <option value="">{dict.home.chooseDistrict}</option>
          <DistrictOptions districts={data.districts} locale={locale} />
        </select>
        <button type="submit" className="btn btn-main">{t.add}</button>
      </form>
    </div>
  );
}
