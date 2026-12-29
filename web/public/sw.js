// EPI-NET service worker: keeps the site and its last data on the device, so it
// opens without a connection. Nothing personal is stored: only the public pages,
// the public data files and the site's own scripts.
//
// Pages and data: network first (fresh when online), the saved copy when not.
// Built scripts (/_next/static, names change with content): saved copy first.

const VERSION = "v10";
const SHELL = `epinet-shell-${VERSION}`;
// Not versioned, so the last good forecast survives a site update.
const DATA = "epinet-data";
const LANGS = ["en", "si", "ta"];
const PAGES = ["/", ...LANGS.flatMap((l) => ["", "fever/", "safety/", "weather/", "data/", "method/"].map((p) => `/${l}/${p}`))];
const FILES = [
  "/manifest.webmanifest",
  "/data/districts.geojson",
  "/data/hospitals.json",
  "/icons/icon-192.png",
];
const DATA_HOSTS = ["raw.githubusercontent.com"];
// Same addresses as src/lib/data.ts, saved at install so the first visit already works offline.
const LIVE = "https://raw.githubusercontent.com/n1wan7ha/epi-net_dengue/live-forecasts/site";
const DATA_FILES = ["latest", "alerts", "drivers", "weather"].map((name) => `${LIVE}/${name}.json`);
const WAIT_MS = 4000;

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL);
      await cache.addAll(FILES);
      const assets = new Set();
      for (const page of PAGES) {
        const response = await fetch(page, { cache: "reload" });
        if (!response.ok) continue;
        await cache.put(page, response.clone());
        const html = await response.text();
        for (const match of html.matchAll(/\/_next\/static\/[^"'\s)\\]+/g)) assets.add(match[0]);
      }
      // One missing script should not stop the rest from being saved.
      await Promise.all([...assets].map((asset) => cache.add(asset).catch(() => undefined)));
      const data = await caches.open(DATA);
      await Promise.all(
        DATA_FILES.map((file) =>
          fetch(file, { cache: "no-cache" })
            .then(async (response) => ((await goodData(response)) ? data.put(file, response) : undefined))
            .catch(() => undefined),
        ),
      );
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith("epinet-shell-") && name !== SHELL) await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

/** A data file that is missing, cut short or not JSON must never replace the last good copy. */
async function goodData(response) {
  if (!response.ok) return false;
  try {
    const file = await response.clone().json();
    return !response.url.endsWith("/latest.json") || file.districts?.length === 25;
  } catch {
    return false;
  }
}

/** Try the network for a few seconds, then fall back to the saved copy; save fresh answers. */
async function networkFirst(request, cacheName, key = request) {
  const cache = await caches.open(cacheName);
  const network = fetch(request).then(async (response) => {
    if (cacheName === DATA && !(await goodData(response))) throw new Error("damaged data file");
    if (response.ok) await cache.put(key, response.clone());
    return response;
  });
  network.catch(() => {}); // a late failure after the timeout is expected offline
  const timeout = new Promise((resolve) => setTimeout(() => resolve(null), WAIT_MS));
  try {
    const fast = await Promise.race([network, timeout]);
    if (fast) return fast;
  } catch {
    // offline: use the saved copy below
  }
  const saved = await cache.match(key, { ignoreSearch: true });
  if (saved) return saved;
  return network;
}

async function savedFirst(request) {
  const cache = await caches.open(SHELL);
  const saved = await cache.match(request);
  if (saved) return saved;
  const response = await fetch(request);
  if (response.ok) await cache.put(request, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  if (DATA_HOSTS.includes(url.hostname)) {
    // Weekly forecast and weather advisories; the key drops the query so one copy is kept.
    event.respondWith(networkFirst(request, DATA, url.origin + url.pathname));
    return;
  }
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/_next/static/")) {
    event.respondWith(savedFirst(request));
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(
      networkFirst(request, SHELL, url.pathname).then(
        (response) => response,
        async () => (await caches.match(url.pathname)) ?? (await caches.match("/en/")) ?? Response.error(),
      ),
    );
    return;
  }
  event.respondWith(networkFirst(request, SHELL));
});
