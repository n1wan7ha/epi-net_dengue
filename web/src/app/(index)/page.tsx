import Link from "next/link";

/** The site lives under /en, /si and /ta; the root page only points there. */
export default function Index() {
  return (
    <main className="mx-auto max-w-md p-8 text-center">
      <h1 className="mb-4 text-xl font-semibold">EPI-NET Dengue</h1>
      <ul className="space-y-2">
        <li><Link lang="si" href="/si/">සිංහල</Link></li>
        <li><Link lang="ta" href="/ta/">தமிழ்</Link></li>
        <li><Link lang="en" href="/en/">English</Link></li>
      </ul>
    </main>
  );
}
