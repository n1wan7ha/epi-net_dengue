"use client";

import { useEffect, useState } from "react";
import { ALERTS_URL, type Alerts, DATA_URL, load, type SiteData } from "@/lib/data";
import { type Dictionary, type Locale, formatDate, formatDateTime } from "@/lib/i18n";

const DAY = 86_400_000;

/** "3 hours ago", "2 days ago" in the reader's language. */
function ago(iso: string, now: number, locale: Locale): string {
  const tag = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[locale];
  const format = new Intl.RelativeTimeFormat(tag, { numeric: "auto" });
  const minutes = Math.round((new Date(iso).getTime() - now) / 60_000);
  if (Math.abs(minutes) < 60) return format.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 48) return format.format(hours, "hour");
  return format.format(Math.round(hours / 24), "day");
}

/** When each part of the site's data was last updated, and whether the device is offline. */
export function DataStatus({ locale, dict }: { locale: Locale; dict: Dictionary }) {
  const t = dict.status;
  const [data, setData] = useState<SiteData | null>(null);
  const [alerts, setAlerts] = useState<Alerts | null>(null);
  const [now, setNow] = useState(0);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    load<SiteData>([DATA_URL, "/data/latest.json"]).then(setData, () => undefined);
    load<Alerts>([ALERTS_URL]).then(setAlerts, () => undefined);
    const tick = () => setNow(Date.now());
    const network = () => setOffline(!navigator.onLine);
    tick();
    network();
    const timer = setInterval(tick, 60_000);
    window.addEventListener("online", network);
    window.addEventListener("offline", network);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", network);
      window.removeEventListener("offline", network);
    };
  }, []);

  if (!data && !alerts && !offline) return null;
  const nextDue = data ? new Date(new Date(data.issued).getTime() + 7 * DAY).toISOString() : null;

  return (
    <section aria-label={t.label} className="border-b border-line bg-surface px-4 py-1.5 text-xs text-ink-2">
      <div className="mx-auto flex max-w-6xl flex-wrap gap-x-4 gap-y-1">
        <span className="font-semibold text-ink">{t.label}</span>
        {data && (
          <>
            <span>
              {t.forecast}: <time dateTime={data.made}>{formatDateTime(data.made, locale)}</time> (
              {ago(data.made, now, locale)})
            </span>
            <span>
              {t.official}: <time dateTime={data.newest_official_week_end}>{formatDate(data.newest_official_week_end, locale)}</time>
            </span>
          </>
        )}
        {alerts && (
          <span>
            {t.weather}: <time dateTime={alerts.checked}>{formatDateTime(alerts.checked, locale)}</time> (
            {ago(alerts.checked, now, locale)})
          </span>
        )}
        {nextDue && (
          <span>
            {t.next}: <time dateTime={nextDue}>{formatDate(nextDue, locale)}</time>
          </span>
        )}
        {offline && (
          <span role="status" className="font-semibold" style={{ color: "var(--warning)" }}>
            {t.offline}
          </span>
        )}
      </div>
    </section>
  );
}
