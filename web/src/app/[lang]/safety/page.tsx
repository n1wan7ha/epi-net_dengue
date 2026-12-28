import Link from "next/link";
import { notFound } from "next/navigation";
import { Badge } from "@/components/Badge";
import { Garden, GardenProgress } from "@/components/Garden";
import { ReminderButton } from "@/components/ReminderButton";
import { Steps } from "@/components/Steps";
import { getDictionary, hasLocale } from "@/lib/i18n";

export default async function CleanUpPage({ params }: PageProps<"/[lang]/safety">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  const c = dict.clean;
  return (
    <article>
      <div className="hero">
        <div className="in">
          <header className="answer">
            <h1 className="t1">{c.title}</h1>
            <p>{c.intro}</p>
          </header>
          <Garden dict={dict} />
        </div>
      </div>
      <GardenProgress dict={dict} />
      <div className="band">
        <div className="in two">
          <section className="grid gap-5">
            <h2 className="t2">{c.listTitle}</h2>
            <Steps items={c.list} />
            <ReminderButton dict={dict} />
          </section>
          <section className="grid gap-4">
            <h2 className="t2">{dict.safety.biteTitle}</h2>
            <Steps items={dict.safety.bite} />
            {/* The hospital list used to be on this page, so old links with #hospitals end here. */}
            <p id="hospitals">
              <Link href={`/${lang}/fever/#hospitals`} className="btn btn-red">{dict.now.need[0][0]}</Link>
            </p>
            <p className="soft"><Badge text={dict.badges.curated} help={dict.badges.curatedHelp} /> {dict.safety.sources}</p>
          </section>
        </div>
      </div>
    </article>
  );
}
