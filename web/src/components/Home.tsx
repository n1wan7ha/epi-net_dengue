"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { band, type District, load, loadForecast, MEDIAN, nextDue, type SiteData, sriLankaToday } from "@/lib/data";
import { findDistrict, type Shapes } from "@/lib/district";
import { type Dictionary, type Locale, formatChance, formatDate, formatNumber, formatShortDate, formatWeek } from "@/lib/i18n";
import { levelStyle, oftenTooLow, openWeeks, startWeek, weeksAhead } from "@/lib/level";
import { change, useMine } from "@/lib/mine";
import { shareText } from "@/lib/share";
import { look, slug, useView } from "@/lib/view";
import { AboutData } from "./AboutData";
import { Badge } from "./Badge";
import { Freshness, LoadFailed } from "./Freshness";
import { GardenSection } from "./Garden";
import { MyPlaces } from "./MyPlaces";
import { RangeBar } from "./RangeBar";
import { RiskMap } from "./RiskMap";
import { Why } from "./Why";

type Status = "idle" | "locating" | "denied" | "unavailable" | "outside" | "nearby";

const PICTURES = [
  <svg key="water" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="32" fill="#a9dcd8" /><path d="M18 24h28l-5 26H23z" fill="#e23d5b" /><path d="M36 24h10l-5 26h-5z" fill="#b3203f" /><path d="M44 16c8 4 12 12 8 20" fill="none" stroke="#2b8fc0" strokeWidth="5" strokeLinecap="round" /></svg>,
  <svg key="bites" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="32" fill="#f7b733" /><path d="M24 26h16v28H24z" fill="#1f5b43" /><path d="M33 26h7v28h-7z" fill="#17452f" /><path d="M27 16h10v10H27z" fill="#fffdf7" /><g fill="#fffdf7"><circle cx="46" cy="17" r="2.5" /><circle cx="52" cy="13" r="2.5" /><circle cx="52" cy="21" r="2.5" /></g></svg>,
  <svg key="fever" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="32" fill="#e58d6c" /><path d="M28 12h9v26a10 10 0 1 1-9 0z" fill="#fffdf7" /><path d="M31 24h3v17a6 6 0 1 1-3 0z" fill="#7d2015" /></svg>,
];

export function Home({ locale, dict, first, madeAt }: { locale: Locale; dict: Dictionary; first: SiteData | null; madeAt: number }) {
  const t = dict.now;
  const [data, setData] = useState<SiteData | null>(first);
  const [shapes, setShapes] = useState<Shapes | null>(null);
  const [failed, setFailed] = useState(false);
  const [step, setStep] = useState<number | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  // The page may have been made up to an hour ago (or saved offline): use the reader's own clock once it runs.
  const [now, setNow] = useState(madeAt);
  const today = sriLankaToday(now);
  const mine = useMine();
  const view = useView();

  const refresh = useCallback(() => {
    loadForecast().then(
      (newest) => {
        setData(newest);
        setFailed(false);
        setNow(Date.now());
      },
      () => {
        setFailed(true);
        setNow(Date.now());
      },
    );
  }, []);

  useEffect(() => {
    refresh();
    load<Shapes>(["/data/districts.geojson"]).then(setShapes, () => undefined);
  }, [refresh]);

  const home = data?.districts.find((d) => d.code === mine.district) ?? data?.districts[0];
  const district = (view && data?.districts.find((d) => slug(d) === view.place)) || home;
  const weeks = district ? openWeeks(district.forecast, today) : [];
  const week = weeks.find((f) => f.step === step) ?? weeks.find((f) => f.week_start === view?.week) ?? (weeks.length > 0 ? startWeek(weeks, today) : undefined);
  const level = band(week?.outbreak_chance);
  const place = district?.name[locale] ?? "";

  /** Save a district as the visitor's own. */
  const choose = (code: string) => {
    change({ district: code });
    look(null);
  };
  /** Only look at a district: the saved one stays. */
  const show = (d: District) => look(d.code === home?.code ? null : { place: slug(d), week: null });

  function locate() {
    if (!shapes || !("geolocation" in navigator)) {
      setStatus("unavailable");
      return;
    }
    setStatus("locating");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const found = findDistrict(shapes, coords.longitude, coords.latitude);
        if (found) choose(found.code);
        setStatus(!found ? "outside" : found.inside ? "idle" : "nearby");
      },
      (error) => setStatus(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable"),
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 0 },
    );
  }

  const optionName = (f: (typeof weeks)[number]) => {
    const ahead = weeksAhead(f, today);
    const days = formatWeek(f, locale);
    if (ahead === 0) return `${t.thisWeek} (${days})`;
    if (ahead === 1) return `${t.nextWeek} (${days})`;
    return days;
  };
  const inWeek = () => {
    if (!week) return "";
    const ahead = weeksAhead(week, today);
    if (ahead === 0) return t.inThisWeek;
    if (ahead === 1) return t.inNextWeek;
    return t.inWeekOf.replace("{date}", formatShortDate(week.week_start, locale));
  };
  const sentence = (level === null ? t.sayNone : t.say[level]).replace("{place}", place).replace("{when}", inWeek());
  const message = status === "idle" ? "" : dict.home.mine[status];
  const needs = [
    { href: `/${locale}/fever/`, hot: true },
    { href: "#places", hot: false },
    { href: `/${locale}/safety/`, hot: false },
    { href: `/${locale}/weather/`, hot: false },
  ];

  const places = mine.places.flatMap((p) => data?.districts.find((d) => d.code === p.code) ?? []);
  const quick = home && places.length > 0 ? [...new Map([home, ...places].map((d) => [d.code, d])).values()] : [];
  const [medicine, doctor] = splitAdvice(t.todo[2][1]);

  return (
    <>
      <section className="hero">
        <div className="in">
          {!data && (
            <div className="answer">
              <h1 className="t1">{dict.site.tagline}</h1>
              {failed ? (
                <LoadFailed dict={dict} retry={() => { setFailed(false); refresh(); }} />
              ) : (
                <p aria-live="polite" className="t3">{dict.home.loading}</p>
              )}
            </div>
          )}
          {data && district && (
            <>
              <div className="answer">
                <Freshness issued={data.issued} now={now} locale={locale} dict={dict} />
                <div className="pick">
                  <label>
                    {t.where}
                    <select id="where" value={district.code} onChange={(e) => choose(e.target.value)}>
                      <DistrictOptions districts={data.districts} locale={locale} />
                    </select>
                  </label>
                  <button type="button" className="btn" onClick={locate} disabled={status === "locating"}>
                    {dict.home.mine.button}
                  </button>
                </div>
                <p aria-live="polite" className="soft empty:hidden">{message}</p>
                {district.name.en === "Ampara" && <p className="soft">{t.kalmunai}</p>}
                <ul className="chips" aria-label={dict.places.title}>
                  {quick.map((d) => {
                    const l = band(d.forecast.find((f) => f.step === week?.step)?.outbreak_chance);
                    return (
                      <li key={d.code}>
                        <button type="button" aria-pressed={d.code === district.code} onClick={() => show(d)}>
                          {d.name[locale]} <span className="level" style={levelStyle(l)}>{l === null ? dict.home.noData : t.levels[l]}</span>
                        </button>
                      </li>
                    );
                  })}
                  <li><a href="#places">{t.addChip}</a></li>
                </ul>
                {week ? (
                  <>
                    <h1 className="t1" aria-live="polite">{sentence}</h1>
                    <ul className="gauge" aria-label={dict.home.mapTitle}>
                      {t.levels.map((name, i) => (
                        <li key={name} style={levelStyle(i)} aria-current={i === level ? "true" : undefined}>{name}</li>
                      ))}
                    </ul>
                    <p>
                      {level ? t.whyHigh : t.whyLow} <Badge text={dict.badges.forecast} help={dict.badges.forecastHelp} />
                    </p>
                    <fieldset>
                      <legend className="font-semibold">{t.when}</legend>
                      <div className="weeks">
                        {weeks.map((f) => {
                          const l = band(f.outbreak_chance);
                          return (
                            <label key={f.step} style={levelStyle(l)}>
                              <input type="radio" name="week" className="sr-only" checked={f.step === week.step} onChange={() => setStep(f.step)} />
                              <time dateTime={f.week_start}>{formatShortDate(f.week_start, locale)}</time>
                              <span>{l === null ? dict.home.noData : t.levels[l]}</span>
                              <span className="dots" aria-hidden="true">
                                {t.levels.map((name, i) => <i key={name} data-on={l !== null && i <= l ? "" : undefined} />)}
                              </span>
                            </label>
                          );
                        })}
                      </div>
                    </fieldset>
                    <p className="flex flex-wrap gap-2.5">
                      <a
                        className="btn btn-main"
                        rel="noopener"
                        target="_blank"
                        href={`https://wa.me/?text=${encodeURIComponent(shareText(sentence, district, week, data.made, locale, dict))}`}
                      >
                        {t.share}
                      </a>
                      <a href="#map" className="btn">{t.seeMap}</a>
                    </p>
                  </>
                ) : (
                  <h1 className="t2">{t.ended}</h1>
                )}
              </div>
              <div className="card">
                <p className="soft">
                  {t.source.replace("{date}", formatDate(data.newest_official_week_end, locale))}{" "}
                  {dict.about.made.replace("{date}", formatDate(data.made, locale)).replace("{next}", formatDate(nextDue(data.issued), locale))}
                </p>
                {week && (
                  <>
                    <RangeBar district={district} week={week} when={optionName(week)} locale={locale} dict={dict} />
                    {weeks.some((f) => oftenTooLow(f.week_end)) && <p role="note" className="font-semibold">{t.tooLow}</p>}
                    <div className="grid gap-2">
                      <Numbers district={district} week={week} locale={locale} dict={dict} />
                      <Why code={district.code} step={week.step} issued={data.issued} locale={locale} dict={dict} />
                      <AboutData data={data} locale={locale} dict={dict} />
                    </div>
                  </>
                )}
                <p className="soft">{t.unofficial}</p>
              </div>
            </>
          )}
        </div>
      </section>

      <section className="need band">
        <div className="in">
          <h2 className="t2">{t.needTitle}</h2>
          <div className="need-grid">
            {t.need.map(([title, text], i) => (
              <Link key={title} href={needs[i].href} className={needs[i].hot ? "hot" : undefined}>
                <strong>{title}</strong>
                <span>{text}</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="band">
        <div className="in">
          <h2 className="t2">{(level ?? 0) > 1 ? t.todoHigh.replace("{place}", place) : t.todoLow}</h2>
          <ul className="three">
            {t.todo.map(([title, text], i) => (
              <li key={title}>
                {PICTURES[i]}
                <h3 className="t3">{title}</h3>
                {i < 2 ? (
                  <p className="mt-1">{text}</p>
                ) : (
                  <div className="mt-1 grid gap-2">
                    <p className="medicine">{medicine}</p>
                    {doctor && <p>{doctor}</p>}
                    <p><Link href={`/${locale}/fever/`} className="font-semibold underline underline-offset-4">{t.need[0][1]}</Link></p>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <GardenSection dict={dict} />

      {data && home && district && week && (
        <section className="band" id="map">
          <div className="in two">
            <div>
              <h2 className="t2">{t.mapTitle}</h2>
              <p className="soft mb-3 mt-1">{t.mapHelp}</p>
              {shapes && (
                <RiskMap
                  shapes={shapes}
                  districts={data.districts}
                  step={week.step}
                  selected={district.code}
                  onSelect={choose}
                  locale={locale}
                  bands={t.levels}
                  noData={dict.home.noData}
                  title={t.mapTitle}
                />
              )}
            </div>
            <div className="grid content-start gap-5">
              <div id="places">
                <MyPlaces data={data} home={home} shown={district} onShow={show} step={week.step} locale={locale} dict={dict} />
              </div>
              <p className="font-semibold">{t.notSafe}</p>
              <p>{dict.home.mapHelp}</p>
              <p>
                <Link className="btn" href={`/${locale}/data/`}>{t.moreData}</Link>
              </p>
            </div>
          </div>
        </section>
      )}
    </>
  );
}

/** The first two sentences say which medicine; the rest says when to see a doctor. */
function splitAdvice(text: string): [string, string] {
  const sentences = text.split(/(?<=\.)\s+/);
  return [sentences.slice(0, 2).join(" "), sentences.slice(2).join(" ")];
}

export function DistrictOptions({ districts, locale }: { districts: District[]; locale: Locale }) {
  return [...districts]
    .sort((a, b) => a.name[locale].localeCompare(b.name[locale], locale))
    .map((d) => (
      <option key={d.code} value={d.code}>{d.name[locale]}</option>
    ));
}

function Numbers({ district, week, locale, dict }: { district: District; week: District["forecast"][number]; locale: Locale; dict: Dictionary }) {
  const t = dict.now;
  const n = (value: number) => formatNumber(Math.round(value), locale);
  const newest = district.official.filter((o) => o.cases !== null).at(-1);
  const lines = [
    t.likely.replace("{n}", n(week.cases[MEDIAN])).replace("{low}", n(week.cases[1])).replace("{high}", n(week.cases[5])),
    week.usual != null && t.usual.replace("{n}", n(week.usual)),
    newest && t.newest.replace("{date}", formatDate(newest.week_end, locale)).replace("{n}", n(newest.cases ?? 0)),
    week.outbreak_chance != null && t.chance.replace("{pct}", formatChance(week.outbreak_chance, locale)),
  ].filter((line): line is string => Boolean(line));
  return (
    <details className="border-t pt-2" style={{ borderColor: "var(--ink)" }}>
      <summary className="min-h-8 cursor-pointer font-semibold">{t.numbers}</summary>
      <ul className="mt-1 space-y-1">
        {lines.map((line) => <li key={line}>{line}</li>)}
      </ul>
    </details>
  );
}
