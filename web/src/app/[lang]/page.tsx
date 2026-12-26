import { notFound } from "next/navigation";
import { Dashboard } from "@/components/Dashboard";
import { getDictionary, hasLocale } from "@/lib/i18n";

export default async function Home({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  return <Dashboard locale={lang} dict={getDictionary(lang)} />;
}
