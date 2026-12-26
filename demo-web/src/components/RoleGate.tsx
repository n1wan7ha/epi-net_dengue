"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { ROLE_NAMES, type Role } from "@/lib/api";
import { type Me, useMe } from "@/lib/session";

/** Shows the screen only to the roles it is for. The API checks again; this is for people. */
export function RoleGate({ roles, children }: { roles: Role[]; children: (me: Me) => ReactNode }) {
  const me = useMe();
  if (!me) return <p>Loading…</p>;
  if (!roles.includes(me.role)) {
    return (
      <p className="rounded border border-amber-400 bg-amber-50 p-3">
        This screen is for: {roles.map((r) => ROLE_NAMES[r]).join(", ")}.{" "}
        <Link href="/" className="underline">
          Sign in with a mock account
        </Link>
        .
      </p>
    );
  }
  return <>{children(me)}</>;
}
