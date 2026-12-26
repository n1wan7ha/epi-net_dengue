"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ROLE_NAMES, type Role, setToken } from "@/lib/api";
import { useMe } from "@/lib/session";

const LINKS: { href: string; label: string; roles: Role[] | "all" }[] = [
  { href: "/report/", label: "Report a site", roles: ["anon", "citizen"] },
  { href: "/track/", label: "Track a report", roles: ["anon", "citizen"] },
  { href: "/my-reports/", label: "My reports", roles: ["citizen"] },
  { href: "/dashboard/", label: "Triage", roles: ["moh_officer", "rdhs", "admin"] },
  { href: "/phi/", label: "My tasks", roles: ["phi"] },
  { href: "/admin/", label: "Bulletins", roles: ["moh_officer", "admin"] },
  { href: "/map/", label: "Map", roles: "all" },
];

export function Nav() {
  const me = useMe();
  const path = usePathname();
  const router = useRouter();
  const role = me?.role ?? "anon";
  const links = LINKS.filter((l) => l.roles === "all" || l.roles.includes(role));
  return (
    <nav aria-label="Demo" className="border-b border-slate-300 bg-white">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2 text-sm">
        <Link href="/" className="font-semibold">
          EPI-NET staff demo
        </Link>
        {links.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={path === l.href ? "page" : undefined}
            className="underline-offset-4 hover:underline aria-[current=page]:font-semibold aria-[current=page]:underline"
          >
            {l.label}
          </Link>
        ))}
        <span className="ml-auto text-slate-600">
          {me ? (role === "anon" ? ROLE_NAMES.anon : `${me.display_name} · ${ROLE_NAMES[role]}`) : "…"}
        </span>
        {role !== "anon" && (
          <button
            type="button"
            onClick={() => {
              setToken(null);
              router.push("/");
            }}
            className="rounded border border-slate-400 px-2 py-0.5"
          >
            Sign out
          </button>
        )}
      </div>
    </nav>
  );
}
