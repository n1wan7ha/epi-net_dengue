"use client";

// Talks to the demo API on the same address. The browser already sends the demo password
// (Basic-Auth) by itself; after a mock sign-in we send the account's token instead.

export type Role = "anon" | "citizen" | "phi" | "moh_officer" | "rdhs" | "admin";

export const ROLE_NAMES: Record<Role, string> = {
  anon: "Public (not signed in)",
  citizen: "Citizen",
  phi: "Public Health Inspector",
  moh_officer: "MOH officer",
  rdhs: "RDHS epidemiologist",
  admin: "Administrator",
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

// sessionStorage: the token is gone when the tab closes.
const TOKEN_KEY = "epinet-demo-token";
export const AUTH_EVENT = "epinet-auth";

export function getToken(): string | null {
  return typeof window === "undefined" ? null : sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event(AUTH_EVENT));
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/v1${path}`, { ...init, headers, credentials: "same-origin" });
  const isJson = (response.headers.get("content-type") ?? "").includes("json");
  const body = isJson ? await response.json() : null;
  if (!response.ok) {
    if (response.status === 401 && token) setToken(null); // expired: back to the public
    throw new ApiError(response.status, body?.detail ?? response.statusText);
  }
  return body as T;
}

export function post<T>(path: string, data: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: JSON.stringify(data) });
}

/** A random UUID, also where crypto.randomUUID is missing (plain http on another computer). */
export function newUuid(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

const DATE_TIME = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Colombo",
});

export function formatDateTime(value: string | null | undefined): string {
  return value ? DATE_TIME.format(new Date(value)) : "–";
}

export function errorText(error: unknown): string {
  return error instanceof ApiError ? `${error.message} (${error.status})` : String(error);
}
