"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { errorText, post, ROLE_NAMES, type Role, setToken } from "@/lib/api";
import { Alert, button, Card, input } from "./ui";

const ACCOUNTS: { username: string; role: Role; note: string }[] = [
  { username: "citizen.1", role: "citizen", note: "a member of the public with an account" },
  { username: "phi.colombo.1a", role: "phi", note: "inspector in Colombo MOH area 1" },
  { username: "moh.colombo.1", role: "moh_officer", note: "officer of Colombo MOH area 1" },
  { username: "rdhs.colombo", role: "rdhs", note: "reads every MOH area in Colombo" },
  { username: "admin", role: "admin", note: "everything, and the audit log" },
];

const HOME: Record<Role, string> = {
  anon: "/report/",
  citizen: "/my-reports/",
  phi: "/phi/",
  moh_officer: "/dashboard/",
  rdhs: "/dashboard/",
  admin: "/dashboard/",
};

export function SignIn() {
  const router = useRouter();
  const [username, setUsername] = useState(ACCOUNTS[2].username);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const found = await post<{ access_token: string; role: Role }>("/demo/token", {
        username,
        password,
      });
      setToken(found.access_token);
      router.push(HOME[found.role]);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Card title="Sign in with a mock account">
        <form onSubmit={submit} className="space-y-3">
          <fieldset>
            <legend className="mb-1 font-medium">Account</legend>
            <ul className="space-y-1">
              {ACCOUNTS.map((a) => (
                <li key={a.username}>
                  <label className="flex items-baseline gap-2">
                    <input
                      type="radio"
                      name="account"
                      checked={username === a.username}
                      onChange={() => setUsername(a.username)}
                    />
                    <span>
                      <code>{a.username}</code> · {ROLE_NAMES[a.role]}, {a.note}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
            <label className="mt-2 block text-sm">
              Or any other account name (for example <code>moh.kandy.2</code>):{" "}
              <input
                className={input}
                value={username}
                onChange={(e) => setUsername(e.target.value.trim())}
                autoComplete="username"
              />
            </label>
          </fieldset>
          <label className="block">
            <span className="font-medium">Demo account password</span>
            <br />
            <input
              type="password"
              className={input}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </label>
          <button className={button} disabled={busy}>
            Sign in
          </button>
          {error && <Alert kind="error">{error}</Alert>}
        </form>
      </Card>
      <Card title="Or use it as the public">
        <p>
          Members of the public need no account:{" "}
          <Link href="/report/" className="underline">
            report a breeding site
          </Link>{" "}
          or{" "}
          <Link href="/track/" className="underline">
            track a report
          </Link>
          .
        </p>
      </Card>
    </>
  );
}
