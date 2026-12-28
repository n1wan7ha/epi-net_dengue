import { notFound } from "next/navigation";
import { AlertBanner } from "@/components/AlertBanner";
import { Steps } from "@/components/Steps";
import { getDictionary, hasLocale } from "@/lib/i18n";

/** Steps follow the wording of official warnings; each block names its source. */
export default async function WeatherPage({ params }: PageProps<"/[lang]/weather">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  const w = dict.weather;
  return (
    <article className="band">
      <div className="in grid gap-8">
        <header><h1 className="t1">{w.title}</h1><p className="mt-2">{w.intro}</p></header>
        <AlertBanner locale={lang} dict={dict} />
        <div className="grid gap-10 md:grid-cols-2">
          {w.hazards.map((h) => (
            <section key={h.id} id={h.id} className="grid content-start gap-3">
              <h2 className="t2">{h.title}</h2>
              <Steps items={h.steps} />
              <p className="soft">{h.source}</p>
            </section>
          ))}
          <section className="grid content-start gap-3">
            <h2 className="t2">{w.numbers}</h2>
            <p><a href="tel:1990" className="text-3xl font-bold underline underline-offset-4">1990</a> {w.n1990}</p>
            <p><a href="tel:117" className="text-3xl font-bold underline underline-offset-4">117</a> {w.n117}</p>
            <p className="font-semibold">{w.after}</p>
          </section>
        </div>
      </div>
    </article>
  );
}
