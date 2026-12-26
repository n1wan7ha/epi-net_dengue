import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertBanner } from "@/components/AlertBanner";
import { DataStatus } from "@/components/DataStatus";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { ServiceWorker } from "@/components/ServiceWorker";
import { getDictionary, hasLocale, LOCALES } from "@/lib/i18n";
import "../globals.css";

export const dynamicParams = false;

export const viewport: Viewport = { themeColor: "#0e3d7e" };

export function generateStaticParams() {
  return LOCALES.map((lang) => ({ lang }));
}

export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!hasLocale(lang)) return {};
  const dict = getDictionary(lang);
  return { title: dict.site.name, description: dict.site.tagline };
}

export default async function LangLayout({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  const nav = [
    { href: `/${lang}/`, label: dict.site.nav.home },
    { href: `/${lang}/safety/`, label: dict.site.nav.safety },
    { href: `/${lang}/method/`, label: dict.site.nav.method },
  ];
  return (
    <html lang={lang} className="h-full antialiased">
      <body className="flex min-h-full flex-col font-sans">
        <ServiceWorker />
        <a
          href="#content"
          className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:rounded focus:bg-surface focus:px-3 focus:py-2"
        >
          {dict.site.skip}
        </a>
        <header className="border-b border-line bg-surface">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
            <Link href={`/${lang}/`} className="text-lg font-semibold">
              {dict.site.name}
            </Link>
            <nav aria-label={dict.site.name} className="flex flex-wrap gap-4 text-sm">
              {nav.map((item) => (
                <Link key={item.href} href={item.href} className="underline-offset-4 hover:underline">
                  {item.label}
                </Link>
              ))}
            </nav>
            <div className="ml-auto">
              <LanguageSwitcher current={lang} label={dict.site.languages} />
            </div>
          </div>
        </header>
        <DataStatus locale={lang} dict={dict} />
        <AlertBanner locale={lang} dict={dict} />
        {dict.footer.review && (
          <p role="note" className="bg-surface px-4 py-2 text-center text-sm text-ink-2">
            {dict.footer.review}
          </p>
        )}
        <main id="content" className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
          {children}
        </main>
        <footer className="border-t border-line bg-surface">
          <div className="mx-auto max-w-6xl space-y-1 px-4 py-4 text-sm text-ink-2">
            <p>{dict.home.notFor}</p>
            <p>{dict.footer.privacy}</p>
          </div>
        </footer>
      </body>
    </html>
  );
}
