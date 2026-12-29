"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { hasEnded, load, loadForecast, type SiteData, sriLankaToday } from "@/lib/data";
import type { Shapes } from "@/lib/district";
import { type Dictionary, type Locale, formatDate, formatNumber, formatWeek } from "@/lib/i18n";
import { oftenTooLow, startWeek, weeksAhead } from "@/lib/level";
import { change as save, useMine } from "@/lib/mine";
import { AboutData } from "./AboutData";
import { Badge } from "./Badge";
import { Freshness, LoadFailed } from "./Freshness";
import { WeatherCharts } from "./WeatherCharts";
import { ForecastChart } from "./ForecastChart";
import { MAP_SHAPE, RiskMap } from "./RiskMap";
import { ChanceChart, NationalChart, Ranking } from "./SmallCharts";

function Card({ title, badge, children }: { title: string; badge?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-line bg-surface p-4">
      <h2 className="mb-2 text-base font-semibold">
        {title} {badge}
      </h2>
      {children}
    </section>
  );
}

function Kpi({ label, value, help }: { label: string; value: string; help?: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-3">
      <div className="text-sm text-ink-2">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
      {help && <div className="mt-1 text-xs text-ink-2">{help}</div>}
    </div>
  );
}

export function Dashboard({ locale, dict, first, madeAt }: { locale: Locale; dict: Dictionary; first: SiteData | null; madeAt: number }) {
  const t = dict.home;
  const b = dict.badges;
  const [data, setData] = useState<SiteData | null>(first);
  const [shapes, setShapes] = useState<Shapes | null>(null);
  const [failed, setFailed] = useState(false);
  const { district: selected } = useMine();
  const setSelected = (code: string) => save({ district: code });
  const [step, setStep] = useState<number | null>(null);

  // As on the home page: the time the page was made, until the reader's own clock takes over.
  const [now, setNow] = useState(madeAt);
  const today = sriLankaToday(now);

  const refresh = useCallback(() => {
    const fail = () => {
      setFailed(true);
      setNow(Date.now());
    };
    loadForecast().then((newest) => {
      setData(newest);
      setNow(Date.now());
    }, fail);
    load<Shapes>(["/data/districts.geojson"]).then(setShapes, fail);
  }, []);
  useEffect(refresh, [refresh]);

  const national = useMemo(() => {
    if (!data) return [];
    const weeks = data.districts[0].official.map((o) => o.week_end);
    return weeks
      .map((end, i) => {
        const values = data.districts.map((d) => d.official[i]?.cases);
        return values.every((v) => v != null) ? { end, cases: values.reduce((a, v) => a + (v ?? 0), 0) } : null;
      })
      .filter((w): w is { end: string; cases: number } => w !== null);
  }, [data]);

  const again = <LoadFailed dict={dict} retry={() => { setFailed(false); refresh(); }} />;
  if (!data) {
    return (
      <div className="grid gap-3">
        <h1 className="t1">{t.dataTitle}</h1>
        <p>{dict.site.tagline}</p>
        {failed ? (
          again
        ) : (
          <p aria-live="polite">{t.loading}</p>
        )}
      </div>
    );
  }

  const forecasts = data.districts[0].forecast;
  const shown = step ?? startWeek(forecasts, today).step;
  const district = data.districts.find((d) => d.code === selected) ?? data.districts[0];
  const latest = national.at(-1);
  const before = national.at(-2);
  const change = latest && before && before.cases ? (latest.cases - before.cases) / before.cases : null;
  const veryHigh = data.districts.filter((d) => (d.forecast.find((f) => f.step === shown)?.outbreak_chance ?? 0) >= 0.75).length;
  const shownWeek = forecasts.find((f) => f.step === shown)!;
  /** Each week by its days, and whether it is over (an estimate), now or next. */
  const weekKind = (f: (typeof forecasts)[number]) =>
    hasEnded(f.week_end, today) ? t.estimateShort : [dict.now.thisWeek, dict.now.nextWeek][weeksAhead(f, today)];
  const chartText = {
    title: t.forecastTitle,
    help: t.forecastHelp,
    median: t.median,
    range50: t.range50,
    range80: t.range80,
    range95: t.range95,
    officialLine: t.officialLine,
    official: b.official,
    forecast: b.forecast,
    weekEnding: t.weekEnding,
    cases: t.cases,
    table: t.table,
    usual: t.usualColumn,
    estimate: t.estimate,
    estimateShort: t.estimateShort,
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="t1">{t.dataTitle}</h1>
        <p className="mt-1">{dict.site.tagline}</p>
        <p className="mt-1 text-sm text-ink-2">
          {t.issued}: {formatDate(data.issued, locale)} · {t.newest}: {formatDate(data.newest_official_week_end, locale)}
        </p>
        <p className="mt-1 text-sm text-ink-2">{dict.now.pending}</p>
      </div>
      <Freshness issued={data.issued} now={now} locale={locale} dict={dict} />
      <AboutData data={data} locale={locale} dict={dict} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label={`${t.kpi.latestCases} [${b.official}]`} value={latest ? formatNumber(latest.cases, locale) : "–"} help={latest ? `${t.weekEnding} ${formatDate(latest.end, locale)}` : undefined} />
        <Kpi
          label={`${t.kpi.change} [${b.official}]`}
          value={change === null ? "–" : `${change > 0 ? "+" : ""}${formatNumber(Math.round(change * 100), locale)}%`}
        />
        <Kpi label={`${t.kpi.highDistricts} [${b.forecast}]`} value={`${formatNumber(veryHigh, locale)} / 25`} help={t.kpi.highHelp} />
        <Kpi label={t.kpi.weekShown} value={formatWeek(shownWeek, locale)} help={weekKind(shownWeek)} />
      </div>

      <fieldset className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface p-3">
        <legend className="px-1 text-sm font-semibold">
          {t.kpi.weekShown}
        </legend>
        {forecasts.map((f) => (
          <button
            key={f.step}
            type="button"
            onClick={() => setStep(f.step)}
            aria-pressed={f.step === shown}
            className={`rounded border px-2 py-1 text-sm ${f.step === shown ? "border-[var(--ink)] font-semibold" : "border-line"}`}
          >
            {formatWeek(f, locale)}
            {weekKind(f) && <span className="block text-xs text-ink-2">{weekKind(f)}</span>}
          </button>
        ))}
      </fieldset>
      {oftenTooLow(shownWeek.week_end) && <p role="note">{dict.now.tooLow}</p>}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,22rem)_1fr]">
        <Card title={t.mapTitle} badge={<Badge text={b.forecast} help={b.forecastHelp} />}>
          <p className="mb-1 text-sm text-ink-2">{t.mapHelp}</p>
          <p className="mb-2 text-sm font-medium">{t.notPersonal}</p>
          {!shapes && (failed ? again : <div aria-hidden="true" className="max-w-sm" style={{ aspectRatio: MAP_SHAPE }} />)}
          {shapes && <RiskMap
            shapes={shapes}
            districts={data.districts}
            step={shown}
            selected={selected}
            onSelect={setSelected}
            locale={locale}
            bands={t.bands}
            noData={t.noData}
            title={t.mapTitle}
          />}
        </Card>
        <div className="space-y-4">
          <Card title={`${t.forecastTitle}: ${district.name[locale]}`} badge={<Badge text={b.forecast} help={b.forecastHelp} />}>
            <label className="mb-2 block text-sm">
              {t.chooseDistrict}{" "}
              <select
                value={district.code}
                onChange={(e) => setSelected(e.target.value)}
                className="rounded border border-line bg-surface px-2 py-1"
              >
                {[...data.districts]
                  .sort((a, b2) => a.name[locale].localeCompare(b2.name[locale], locale))
                  .map((d) => (
                    <option key={d.code} value={d.code}>
                      {d.name[locale]}
                    </option>
                  ))}
              </select>
            </label>
            <ForecastChart district={district} locale={locale} today={today} text={chartText} />
          </Card>
          <Card title={`${t.chanceTitle}: ${district.name[locale]}`} badge={<Badge text={b.forecast} help={b.forecastHelp} />}>
            <ChanceChart district={district} locale={locale} title={t.chanceTitle} bands={t.bands} />
          </Card>
        </div>
      </div>

      <WeatherCharts code={district.code} place={district.name[locale]} locale={locale} dict={dict} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={`${t.rankTitle} (${formatWeek(shownWeek, locale)})`} badge={<Badge text={b.forecast} help={b.forecastHelp} />}>
          <p className="mb-2 text-sm text-ink-2">{t.notPersonal}</p>
          <Ranking districts={data.districts} step={shown} locale={locale} selected={selected} onSelect={setSelected} bands={t.bands} noData={t.noData} />
        </Card>
        <Card title={t.nationalTitle} badge={<Badge text={b.official} help={b.officialHelp} />}>
          <NationalChart weeks={national} locale={locale} title={t.nationalTitle} text={{ table: t.table, weekEnding: t.weekEnding, cases: t.cases, chance: t.chance }} />
        </Card>
      </div>
    </div>
  );
}
