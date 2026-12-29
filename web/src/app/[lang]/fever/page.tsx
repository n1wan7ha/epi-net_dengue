import { notFound } from "next/navigation";
import { Badge } from "@/components/Badge";
import { HospitalFinder } from "@/components/HospitalFinder";
import { Steps } from "@/components/Steps";
import { getDictionary, hasLocale } from "@/lib/i18n";

/** Danger signs come first: someone opening this page may need to leave at once. */
export default async function FeverPage({ params }: PageProps<"/[lang]/fever">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  const s = dict.safety;
  return (
    <article className="band">
      <div className="in grid gap-8">
        <header>
          <h1 className="t1">{dict.fever.title}</h1>
          <p className="mt-2">{dict.fever.intro} <Badge text={dict.badges.curated} help={dict.badges.curatedHelp} /></p>
          <p role="note" className="soft mt-1">{dict.fever.review}</p>
        </header>
        <div className="two">
          <section aria-labelledby="warning" className="danger grid gap-4">
            <h2 id="warning" className="t2">{s.warningTitle}</h2>
            <Steps items={s.warning} />
            <p className="font-semibold">{s.warningNote}</p>
            <p className="flex flex-wrap items-center gap-3">
              <a href="tel:1990" className="btn" style={{ background: "#fff", color: "#7d2015", border: 0, fontSize: 20, fontWeight: 700 }}>{dict.fever.call}</a>
              {dict.fever.callHelp}
            </p>
          </section>
          <div className="grid gap-6">
            <section><h2 className="t2 mb-3">{s.careTitle}</h2><Steps items={s.care} /></section>
            <section><h2 className="t3 mb-2">{s.signsTitle}</h2><Steps items={s.signs} /></section>
          </div>
        </div>
        <HospitalFinder locale={lang} dict={dict} />
        <footer className="soft grid gap-1"><p>{dict.fever.notDiagnosis}</p><p>{s.sources}</p></footer>
      </div>
    </article>
  );
}
