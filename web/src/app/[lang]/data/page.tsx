import { notFound } from "next/navigation";
import { Dashboard } from "@/components/Dashboard";
import { getDictionary, hasLocale } from "@/lib/i18n";
import { firstForecast } from "@/lib/server";

/** Made again at most once an hour, like the home page. */
export const revalidate = 3600;

const madeAt = () => Date.now();

export default async function DataPage({ params }: PageProps<"/[lang]/data">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  return (
    <div className="band"><div className="in">
      <Dashboard locale={lang} dict={getDictionary(lang)} first={await firstForecast(true)} madeAt={madeAt()} />
    </div></div>
  );
}
