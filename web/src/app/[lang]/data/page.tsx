import { notFound } from "next/navigation";
import { Dashboard } from "@/components/Dashboard";
import { getDictionary, hasLocale } from "@/lib/i18n";

export default async function DataPage({ params }: PageProps<"/[lang]/data">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  return (
    <div className="band"><div className="in"><Dashboard locale={lang} dict={getDictionary(lang)} /></div></div>
  );
}
