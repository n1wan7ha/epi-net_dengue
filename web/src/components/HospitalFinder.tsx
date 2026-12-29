"use client";

import { useEffect, useState } from "react";
import { HOSPITALS_URL, type Hospital, type Hospitals, kilometres, load } from "@/lib/data";
import { type Dictionary, type Locale, formatDate, formatNumber } from "@/lib/i18n";

const NEAREST = 5;

type Row = { hospital: Hospital; km: number | null };
type Status = "idle" | "locating" | "denied" | "unavailable" | "failed";

function localName(h: Hospital, locale: Locale): string {
  if (locale === "si" && h.name_si) return h.name_si;
  if (locale === "ta" && h.name_ta) return h.name_ta;
  return h.name;
}

/**
 * Nearest hospitals. The location is read once in the browser, used to sort the
 * list, and then dropped: it is never sent, saved or kept in the page address.
 */
export function HospitalFinder({ locale, dict }: { locale: Locale; dict: Dictionary }) {
  const t = dict.hospitals;
  const [data, setData] = useState<Hospitals | null>(null);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  const [district, setDistrict] = useState("");

  useEffect(() => {
    load<Hospitals>([HOSPITALS_URL]).then(setData, () => setStatus("failed"));
  }, []);

  function nearMe() {
    if (!("geolocation" in navigator)) {
      setStatus("unavailable");
      return;
    }
    setStatus("locating");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (!data) return;
        const here: [number, number] = [coords.latitude, coords.longitude];
        setRows(
          data.hospitals
            .map((hospital) => ({ hospital, km: kilometres(here, [hospital.lat, hospital.lon]) }))
            .sort((a, b) => a.km - b.km)
            .slice(0, NEAREST),
        );
        setDistrict("");
        setStatus("idle");
      },
      (error) => setStatus(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable"),
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 0 },
    );
  }

  function inDistrict(code: string) {
    setDistrict(code);
    if (!code || !data) {
      setRows(null);
      return;
    }
    setRows(
      data.hospitals
        .filter((h) => h.district === code)
        .map((hospital) => ({ hospital, km: null }))
        .sort((a, b) => localName(a.hospital, locale).localeCompare(localName(b.hospital, locale))),
    );
    setStatus("idle");
  }

  const message = { denied: t.denied, unavailable: t.unavailable, failed: t.failed, locating: t.locating }[
    status as Exclude<Status, "idle">
  ];

  return (
    <section aria-labelledby="hospitals" className="rounded-lg border border-line bg-surface p-4">
      <h2 id="hospitals" className="mb-2 text-lg font-semibold">
        {t.title}
      </h2>
      <p className="mb-3">{t.intro}</p>
      <div className="flex flex-wrap items-end gap-4">
        <button
          type="button"
          onClick={nearMe}
          disabled={!data || status === "locating"}
          className="rounded border border-line bg-page px-3 py-2 font-medium hover:border-ink disabled:opacity-60"
        >
          {t.useLocation}
        </button>
        <label className="flex max-w-full flex-col gap-1 text-sm">
          {t.orDistrict}
          <select
            value={district}
            onChange={(e) => inDistrict(e.target.value)}
            disabled={!data}
            className="rounded border border-line bg-page px-2 py-2"
          >
            <option value="">{t.choose}</option>
            {data &&
              Object.entries(data.districts)
                .sort((a, b) => a[1][locale].localeCompare(b[1][locale]))
                .map(([code, names]) => (
                  <option key={code} value={code}>
                    {names[locale]}
                  </option>
                ))}
          </select>
        </label>
      </div>
      <p className="mt-2 text-sm text-ink-2">{t.privacy}</p>
      <p aria-live="polite" className="mt-2">
        {message}
      </p>
      {rows && (
        <>
          <h3 className="mt-3 font-semibold">{district ? t.inDistrict : t.nearest}</h3>
          {rows.length === 0 ? (
            <p>{t.none}</p>
          ) : (
            <ol className="mt-2 space-y-2">
              {rows.map(({ hospital: h, km }) => (
                <li key={h.osm} className="rounded border border-line p-2">
                  <div className="font-medium">{localName(h, locale)}</div>
                  <div className="text-sm text-ink-2">
                    {km !== null && <>{t.away.replace("{km}", formatNumber(km, locale, 1))} · </>}
                    {data?.districts[h.district]?.[locale] ?? ""}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-4 text-sm">
                    <a
                      href={`https://www.google.com/maps/dir/?api=1&destination=${h.lat},${h.lon}`}
                      className="underline underline-offset-2"
                      rel="noopener"
                    >
                      {t.directions}
                    </a>
                    <a
                      href={`https://www.openstreetmap.org/${h.osm}`}
                      className="underline underline-offset-2"
                      rel="noopener"
                    >
                      {t.map}
                    </a>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </>
      )}
      <p className="mt-3 text-sm text-ink-2">
        {t.note} {data && t.asOf.replace("{date}", formatDate(data.osm_base, locale))}
      </p>
      <p className="mt-1 text-xs text-ink-2">
        {t.credit}{" "}
        <a href="https://www.openstreetmap.org/copyright" className="underline underline-offset-2" rel="noopener">
          © OpenStreetMap
        </a>
      </p>
    </section>
  );
}

