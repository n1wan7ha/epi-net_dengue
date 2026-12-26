"use client";

import { useCallback, useEffect, useState } from "react";
import { api, AUTH_EVENT, type Role } from "./api";

export interface Me {
  role: Role;
  username?: string;
  display_name?: string;
  moh_id?: string | null;
  moh_name?: string | null;
  district_code?: string | null;
  district?: string | null;
}

/** Who is signed in, refreshed whenever someone signs in or out. null while loading. */
export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(null);
  const load = useCallback(() => {
    api<Me>("/me")
      .then(setMe)
      .catch(() => setMe({ role: "anon" }));
  }, []);
  useEffect(() => {
    load();
    window.addEventListener(AUTH_EVENT, load);
    return () => window.removeEventListener(AUTH_EVENT, load);
  }, [load]);
  return me;
}
