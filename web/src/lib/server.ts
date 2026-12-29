import { DATA_URL, type SiteData } from "./data";

/**
 * The newest forecast for the first HTML of the home page, so nobody waits for "Loading".
 * Only the newest official count is kept: the browser then loads the full file by itself.
 *
 * While the site is live an error is thrown on purpose: Next.js then keeps serving the last
 * good page. Only a build may go on without the file.
 */
export async function firstForecast(): Promise<SiteData | null> {
  try {
    const response = await fetch(DATA_URL, { next: { revalidate: 3600 }, signal: AbortSignal.timeout(15_000) });
    if (!response.ok) throw new Error(`forecast file: HTTP ${response.status}`);
    const data = (await response.json()) as SiteData;
    return {
      ...data,
      districts: data.districts.map((d) => ({ ...d, official: d.official.filter((o) => o.cases !== null).slice(-1) })),
    };
  } catch (error) {
    if (process.env.NEXT_PHASE === "phase-production-build") return null;
    throw error;
  }
}
