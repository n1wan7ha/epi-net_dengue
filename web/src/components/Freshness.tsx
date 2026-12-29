"use client";

import { useSyncExternalStore } from "react";
import { type Dictionary, type Locale, formatDate } from "@/lib/i18n";

/** A new forecast is due every 7 days; 2 more days are allowed for a late bulletin. */
const LATE_DAYS = 9;

function watch(tell: () => void) {
  window.addEventListener("online", tell);
  window.addEventListener("offline", tell);
  return () => {
    window.removeEventListener("online", tell);
    window.removeEventListener("offline", tell);
  };
}

/** A clear note above the forecast when it may be old. Nothing is shown when all is well. */
export function Freshness({ issued, now, locale, dict }: { issued: string; now: number; locale: Locale; dict: Dictionary }) {
  const offline = useSyncExternalStore(watch, () => !navigator.onLine, () => false);
  const late = now - Date.parse(issued) > LATE_DAYS * 86_400_000;
  if (!offline && !late) return null;
  const date = formatDate(issued, locale);
  return (
    <p role="status" className="fresh">
      <span aria-hidden="true">⚠ </span>
      {[offline && dict.status.offlineCopy, late && dict.status.late]
        .filter((text): text is string => Boolean(text))
        .map((text) => text.replace("{date}", date))
        .join(" ")}
    </p>
  );
}

/** Shown when no copy of the data could be loaded. */
export function LoadFailed({ dict, retry }: { dict: Dictionary; retry: () => void }) {
  return (
    <div role="alert" className="grid justify-items-start gap-3">
      <p className="t3">{dict.home.error}</p>
      <button type="button" className="btn btn-main" onClick={retry}>{dict.home.tryAgain}</button>
    </div>
  );
}
