import { notFound } from "next/navigation";
import { Results } from "@/components/Results";
import { getDictionary, hasLocale } from "@/lib/i18n";

const REPO = "https://github.com/n1wan7ha/epi-net_dengue";

export default async function MethodPage({ params }: PageProps<"/[lang]/method">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const m = getDictionary(lang).method;
  const sections = [
    [m.rangesTitle, m.ranges],
    [m.outbreakTitle, m.outbreak],
    [m.testTitle, m.test],
  ];
  return (
    <div className="band"><div className="in">
    <article className="max-w-3xl space-y-5">
      <h1 className="t1">{m.title}</h1>
      <p>{m.what}</p>
      <section>
        <h2 className="mb-1 text-lg font-semibold">{m.dataTitle}</h2>
        <ul className="list-disc space-y-1 pl-5">
          {m.data.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
      {sections.map(([title, text]) => (
        <section key={title}>
          <h2 className="mb-1 text-lg font-semibold">{title}</h2>
          <p>{text}</p>
        </section>
      ))}
      <Results locale={lang} text={m} />
      <section>
        <h2 className="mb-1 text-lg font-semibold">{m.limitsTitle}</h2>
        <ul className="list-disc space-y-1 pl-5">
          {m.limits.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
      <section>
        <h2 className="mb-1 text-lg font-semibold">{m.codeTitle}</h2>
        <p>{m.code}</p>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>
            <a className="underline underline-offset-4" href={REPO}>
              {m.repo}
            </a>
          </li>
          <li>
            <a className="underline underline-offset-4" href={`${REPO}/blob/main/docs/model-card.md`}>
              {m.card}
            </a>
          </li>
        </ul>
      </section>
      <p className="text-sm text-ink-2">{m.credits}</p>
    </article>
    </div></div>
  );
}
