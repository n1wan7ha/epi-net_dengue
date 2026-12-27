"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

// Cloudflare Turnstile, the "are you a person" check for reports without an account.
// The API says which site key to use; with none, the check is off and nothing is shown.
// A token works once and for 5 minutes, so the form remounts this after every send.

interface Turnstile {
  render(container: HTMLElement, options: Record<string, unknown>): string;
  remove(widgetId: string): void;
}

declare global {
  interface Window {
    turnstile?: Turnstile;
  }
}

const SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
let loading: Promise<void> | null = null;

function loadScript(): Promise<void> {
  if (window.turnstile) return Promise.resolve();
  // Loaded only on this form, from Cloudflare's own address, as their terms require.
  loading ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      loading = null;
      reject(new Error("The person check could not load."));
    };
    document.head.appendChild(script);
  });
  return loading;
}

export type CheckState = { needed: false } | { needed: true; token: string | null };

export function PersonCheck({ onChange }: { onChange: (state: CheckState) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let widget: string | null = null;
    let gone = false;
    api<{ site_key: string | null }>("/demo/captcha")
      .then(async ({ site_key }) => {
        if (!site_key) {
          onChange({ needed: false });
          return;
        }
        onChange({ needed: true, token: null });
        await loadScript();
        if (gone || !box.current || !window.turnstile) return;
        widget = window.turnstile.render(box.current, {
          sitekey: site_key,
          theme: "light",
          callback: (token: string) => onChange({ needed: true, token }),
          "expired-callback": () => onChange({ needed: true, token: null }),
          "error-callback": () => {
            onChange({ needed: true, token: null });
            setProblem("The person check failed. Reload the page and try again.");
          },
        });
      })
      .catch((e: Error) => setProblem(e.message));
    return () => {
      gone = true;
      if (widget && window.turnstile) window.turnstile.remove(widget);
    };
  }, [onChange]);

  return (
    <div>
      <div ref={box} />
      {problem && <p className="text-sm text-red-800">{problem}</p>}
    </div>
  );
}
