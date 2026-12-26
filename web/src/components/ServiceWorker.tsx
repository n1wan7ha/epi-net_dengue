"use client";

import { useEffect } from "react";

/** Registers public/sw.js in production builds, so the site works offline once visited. */
export function ServiceWorker() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {
      // The site still works without it, only not offline.
    });
  }, []);
  return null;
}
