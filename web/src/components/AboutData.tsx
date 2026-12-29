import Link from "next/link";
import { nextDue, type SiteData } from "@/lib/data";
import { type Dictionary, type Locale, formatDate } from "@/lib/i18n";

const PROOF = "https://github.com/n1wan7ha/epi-net_dengue/blob/main/docs/claims.md";

/** Where the numbers come from, how new they are, and which model made the forecast. */
export function AboutData({ data, locale, dict }: { data: SiteData; locale: Locale; dict: Dictionary }) {
  const t = dict.about;
  const [, weather, population] = dict.method.data;
  const lines = [
    dict.now.source.replace("{date}", formatDate(data.newest_official_week_end, locale)),
    weather,
    population,
    t.made.replace("{date}", formatDate(data.made, locale)).replace("{next}", formatDate(nextDue(data.issued), locale)),
    t.model.replace("{v}", String(data.version)),
    dict.now.pending,
  ];
  return (
    <details className="border-t pt-2" style={{ borderColor: "var(--ink)" }}>
      <summary className="min-h-8 cursor-pointer font-semibold">{t.title}</summary>
      <ul className="mt-1 space-y-1">
        {lines.map((line) => <li key={line}>{line}</li>)}
      </ul>
      <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1">
        <Link href={`/${locale}/method/`} className="underline underline-offset-4">{dict.site.nav.method}</Link>
        <a href={PROOF} className="underline underline-offset-4">{t.proof}</a>
      </p>
    </details>
  );
}
