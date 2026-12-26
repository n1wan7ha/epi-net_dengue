import { notFound } from "next/navigation";
import { Badge } from "@/components/Badge";
import { HospitalFinder } from "@/components/HospitalFinder";
import { getDictionary, hasLocale } from "@/lib/i18n";

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <section className="rounded-lg border border-line bg-surface p-4">
      <h2 className="mb-2 text-lg font-semibold">{title}</h2>
      <ul className="list-disc space-y-1 pl-5">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

export default async function SafetyPage({ params }: PageProps<"/[lang]/safety">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  const s = dict.safety;
  return (
    <article className="space-y-4">
      <h1 className="text-2xl font-semibold">
        {s.title} <Badge text={dict.badges.curated} help={dict.badges.curatedHelp} />
      </h1>
      <p className="max-w-3xl">{s.intro}</p>
      <section
        aria-labelledby="warning"
        className="rounded-lg border-2 p-4"
        style={{ borderColor: "var(--critical)" }}
      >
        <h2 id="warning" className="mb-2 text-lg font-semibold">
          <span aria-hidden="true">⚠ </span>
          {s.warningTitle}
        </h2>
        <ul className="list-disc space-y-1 pl-5">
          {s.warning.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        <p className="mt-2 font-medium">{s.warningNote}</p>
        <p className="mt-2 font-semibold">{s.emergency}</p>
      </section>
      <HospitalFinder locale={lang} dict={dict} />
      <div className="grid gap-4 md:grid-cols-2">
        <List title={s.preventTitle} items={s.prevent} />
        <List title={s.biteTitle} items={s.bite} />
        <List title={s.signsTitle} items={s.signs} />
        <List title={s.careTitle} items={s.care} />
      </div>
      <p className="text-sm text-ink-2">{s.sources}</p>
    </article>
  );
}
