"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ALERT_HOURS, ALERT_STALE_HOURS, ALERTS_URL, type Advisory, type Alerts, load } from "@/lib/data";
import { type Dictionary, type Locale, formatDateTime } from "@/lib/i18n";
import { Badge } from "./Badge";

const HOUR = 3_600_000;

/** The newest advisory of each kind, in the reader's language when DMC wrote one. */
export function choose(items: Advisory[], locale: Locale, now: number): Advisory[] {
  const active = items.filter((a) => now - new Date(a.issued).getTime() <= ALERT_HOURS * HOUR);
  const wantTamil = locale === "ta";
  const byKind = new Map<string, Advisory>();
  for (const item of [...active].sort((a, b) => b.issued.localeCompare(a.issued))) {
    const held = byKind.get(item.kind);
    if (!held || (held.tamil !== wantTamil && item.tamil === wantTamil)) byKind.set(item.kind, item);
  }
  return [...byKind.values()].sort((a, b) => b.issued.localeCompare(a.issued));
}

function useAlerts() {
  const [alerts, setAlerts] = useState<Alerts | null>(null);
  const [now, setNow] = useState(0);

  useEffect(() => {
    load<Alerts>([ALERTS_URL]).then(
      (data) => {
        setAlerts(data);
        setNow(Date.now());
      },
      () => setAlerts(null),
    );
  }, []);

  return { alerts, now };
}

/** One line on every page: which warnings are in force, and where to read what to do. */
export function AlertStrip({ locale, dict }: { locale: Locale; dict: Dictionary }) {
  const { alerts, now } = useAlerts();
  const shown = alerts ? choose(alerts.items, locale, now) : [];
  if (shown.length === 0) return null;
  return (
    <aside className="strip" aria-label={dict.weather.strip}>
      <div className="in">
        <span aria-hidden="true">⚠ </span>
        <strong>{dict.weather.strip}:</strong> {shown.map((a) => dict.alerts.kinds[a.kind]).join(", ")}{" · "}
        <Link href={`/${locale}/weather/`} className="font-semibold underline underline-offset-4">{dict.weather.what}</Link>
      </div>
    </aside>
  );
}

export function AlertBanner({ locale, dict }: { locale: Locale; dict: Dictionary }) {
  const t = dict.alerts;
  const { alerts, now } = useAlerts();
  if (!alerts) return null;
  const shown = choose(alerts.items, locale, now);
  const stale = now - new Date(alerts.checked).getTime() > ALERT_STALE_HOURS * HOUR;

  return (
    <section
      aria-labelledby="dmc-alerts"
      className="rounded-xl border-2 px-5 py-4"
      style={{ borderColor: "var(--warning)", background: "var(--warning-bg)" }}
    >
      <div className="space-y-2">
        <h2 id="dmc-alerts" className="t3">
          <span aria-hidden="true">⚠ </span>
          {t.title} <Badge text={dict.badges.official} help={t.officialHelp} />
        </h2>
        {shown.length === 0 && !stale && <p>{dict.weather.none}</p>}
        {shown.length > 0 && (
          <ul className="space-y-1">
            {shown.map((a) => (
              <li key={a.url}>
                <span className="font-semibold">{t.kinds[a.kind]}</span>
                {" · "}
                <time dateTime={a.issued}>{formatDateTime(a.issued, locale)}</time>
                {" · "}
                <a href={a.url} className="underline underline-offset-2" rel="noopener" lang={a.tamil ? "ta" : "en"}>
                  {a.title}
                </a>{" "}
                <span className="text-ink-2">({a.tamil ? t.pdfTamil : t.pdfEnglish})</span>
              </li>
            ))}
          </ul>
        )}
        {stale && (
          <p role="note">
            {t.stale} <time dateTime={alerts.checked}>{formatDateTime(alerts.checked, locale)}</time>.
          </p>
        )}
        <p className="text-ink-2">
          <a href={`${alerts.source}/`} className="underline underline-offset-2" rel="noopener">
            {t.all}
          </a>
          {" · "}
          <a href={alerts.landslides} className="underline underline-offset-2" rel="noopener">
            {t.landslides}
          </a>
        </p>
      </div>
    </section>
  );
}
