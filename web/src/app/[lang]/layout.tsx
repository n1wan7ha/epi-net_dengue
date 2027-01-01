import type { Metadata, Viewport } from "next";
import { Yaldevi } from "next/font/google";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertStrip } from "@/components/AlertBanner";
import { DataStatus } from "@/components/DataStatus";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { ServiceWorker } from "@/components/ServiceWorker";
import { getDictionary, hasLocale, LOCALES } from "@/lib/i18n";
import "../globals.css";

// Sinhala and Latin letters by Sri Lankan designers, served from our own site. Tamil uses the device font.
const yaldevi = Yaldevi({ subsets: ["latin", "sinhala"], variable: "--font-yaldevi", display: "swap" });

export const dynamicParams = false;

export const viewport: Viewport = { themeColor: "#a9dcd8" };

export function generateStaticParams() {
  return LOCALES.map((lang) => ({ lang }));
}

export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!hasLocale(lang)) return {};
  const dict = getDictionary(lang);
  return {
    metadataBase: new URL("https://epi-net-dengue.vercel.app"),
    title: dict.site.name,
    description: dict.site.tagline,
    openGraph: {
      title: dict.site.name,
      description: dict.site.tagline,
      siteName: "EPI-NET",
      locale: lang,
      type: "website",
      images: [{ url: "/share.png", width: 1200, height: 630, alt: "" }],
    },
    twitter: { card: "summary_large_image" },
  };
}

export default async function LangLayout({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  const [before, after] = dict.footer.by.split("{name}");
  const nav = [
    { href: `/${lang}/`, label: dict.site.nav.home },
    { href: `/${lang}/safety/`, label: dict.site.nav.clean },
    { href: `/${lang}/weather/`, label: dict.site.nav.weather },
    { href: `/${lang}/data/`, label: dict.site.nav.data },
  ];
  return (
    <html lang={lang} className={`${yaldevi.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <ServiceWorker />
        <a
          href="#content"
          className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:rounded focus:bg-surface focus:px-3 focus:py-2"
        >
          {dict.site.skip}
        </a>
        <header className="top">
          <div className="in flex items-center gap-x-5">
            <Link href={`/${lang}/`} className="flex min-w-0 items-center gap-2.5 text-xl font-bold">
              <Image src="/icons/icon-192.png" alt="" width={40} height={40} unoptimized />
              {dict.site.name}
            </Link>
            <div className="ml-auto hidden md:block">
              <LanguageSwitcher current={lang} label={dict.site.languages} />
            </div>
            <Link href={`/${lang}/fever/`} className="btn btn-red ml-auto gap-2 md:ml-0">
              <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M6 1h4v5h5v4h-5v5H6v-5H1V6h5z" fill="currentColor" /></svg>
              {dict.site.nav.fever}
            </Link>
          </div>
        </header>
        <div className="menu">
          <div className="in flex flex-wrap items-center gap-x-5 gap-y-2">
            <div className="md:hidden">
              <LanguageSwitcher current={lang} label={dict.site.languages} />
            </div>
            <nav aria-label={dict.site.name} className="flex flex-wrap gap-x-5">
              {nav.map((item) => (
                <Link key={item.href} href={item.href} className="py-1 font-medium underline-offset-4 hover:underline">
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
        </div>
        <AlertStrip locale={lang} dict={dict} />
        {dict.footer.review && (
          <aside className="bg-surface px-4 py-2 text-center text-sm text-ink-2">{dict.footer.review}</aside>
        )}
        <main id="content" className="w-full flex-1">
          {children}
        </main>
        <footer className="foot band">
          <div className="in grid gap-3">
            <p>{dict.now.notSafe} {dict.home.notFor}</p>
            <p>
              {before}<a href="https://github.com/n1wan7ha">Niwantha Sithumal</a>{after}
            </p>
            <DataStatus locale={lang} dict={dict} />
            <p className="text-sm">{dict.footer.privacy}</p>
            <p className="flex flex-wrap gap-x-5 gap-y-1">
              <Link href={`/${lang}/#app`}>{dict.app.link}</Link>
              <Link href={`/${lang}/method/`}>{dict.site.nav.method}</Link>
              <a href="https://github.com/n1wan7ha/epi-net_dengue">{dict.method.repo}</a>
              <a href="https://github.com/n1wan7ha/epi-net_dengue/blob/main/docs/model-card.md">{dict.method.card}</a>
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
