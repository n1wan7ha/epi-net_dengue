import Image from "next/image";
import type { Dictionary } from "@/lib/i18n";
import app from "@/data/app.json";

const RELEASES = "https://github.com/n1wan7ha/epi-net_dengue/releases";

/** The public Android app, from GitHub. The version and size are in data/app.json. */
export function AppDownload({ dict }: { dict: Dictionary }) {
  const t = dict.app;
  return (
    <section className="band" id="app" style={{ background: "var(--sky)" }} aria-labelledby="app-title">
      <div className="in flex flex-wrap items-start gap-x-8 gap-y-5">
        <Image src="/icons/icon-192.png" alt="" width={88} height={88} unoptimized />
        <div className="grid min-w-0 flex-1 basis-72 gap-3">
          <h2 className="t2" id="app-title">{t.title}</h2>
          <p>{t.text}</p>
          <p>
            <a className="btn btn-main" href={`${RELEASES}/download/${app.tag}/${app.file}`}>
              {t.button.replace("{size}", app.size)}
            </a>
          </p>
          <details>
            <summary className="min-h-8 cursor-pointer font-semibold">{t.how}</summary>
            <ol className="mt-1 list-decimal space-y-1 pl-6">
              {t.steps.map((line) => <li key={line}>{line}</li>)}
            </ol>
            <p className="mt-2 break-all text-sm">{t.check} <code>{app.sha256}</code></p>
          </details>
          <p className="soft">{t.update}</p>
          <p className="soft">
            {t.draft} <a className="underline" href={`${RELEASES}/tag/${app.tag}`}>{t.more.replace("{v}", app.version)}</a>
          </p>
        </div>
      </div>
    </section>
  );
}
