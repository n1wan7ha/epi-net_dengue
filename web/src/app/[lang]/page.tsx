import { notFound } from "next/navigation";
import { AppDownload } from "@/components/AppDownload";
import { Home } from "@/components/Home";
import { getDictionary, hasLocale } from "@/lib/i18n";
import { firstForecast } from "@/lib/server";

/** Made again at most once an hour, so the first HTML already holds this week's forecast. */
export const revalidate = 3600;

/** The time this page was made. The browser puts its own time in its place. */
const madeAt = () => Date.now();

export default async function HomePage({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!hasLocale(lang)) notFound();
  const dict = getDictionary(lang);
  return (
    <>
      <Home locale={lang} dict={dict} first={await firstForecast()} madeAt={madeAt()} />
      <AppDownload dict={dict} />
    </>
  );
}
