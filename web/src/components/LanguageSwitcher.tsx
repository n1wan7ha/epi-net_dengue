"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LOCALES, type Locale } from "@/lib/i18n";

const NAMES: Record<Locale, string> = { en: "English", si: "සිංහල", ta: "தமிழ்" };

/** Links to the same page in the other languages. */
export function LanguageSwitcher({ current, label }: { current: Locale; label: string }) {
  const path = usePathname() ?? `/${current}/`;
  const rest = path.replace(/^\/(en|si|ta)/, "");
  return (
    <nav aria-label={label} className="flex gap-3 text-sm">
      {LOCALES.map((locale) => (
        <Link
          key={locale}
          href={`/${locale}${rest || "/"}`}
          lang={locale}
          hrefLang={locale}
          aria-current={locale === current ? "page" : undefined}
          className={locale === current ? "font-semibold underline underline-offset-4" : "hover:underline"}
        >
          {NAMES[locale]}
        </Link>
      ))}
    </nav>
  );
}
