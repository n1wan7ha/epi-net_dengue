import { notFound } from "next/navigation";
import { Home } from "@/components/Home";
import { getDictionary, hasLocale } from "@/lib/i18n";

export default async function HomePage({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  return <Home locale={lang} dict={getDictionary(lang)} />;
}
