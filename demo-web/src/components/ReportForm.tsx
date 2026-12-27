"use client";

import Link from "next/link";
import { useState } from "react";
import { api, errorText, newUuid } from "@/lib/api";
import { useMe } from "@/lib/session";
import { type CheckState, PersonCheck } from "./PersonCheck";
import { Alert, button, Card, input, secondary } from "./ui";

const CATEGORIES = {
  container: "Containers holding water",
  tyre: "Old tyres",
  drain: "Blocked drain",
  construction: "Building site",
  other: "Something else",
};

interface Made {
  public_ref: string;
  private_token: string | null;
  duplicate: boolean;
  routed_moh_id: string | null;
  needs_manual_moh_confirm: boolean;
  photo_blurred: number | null;
}

export function ReportForm() {
  const me = useMe();
  // One id per filled-in form: sending it twice (a double click, a retry) stores one report.
  const [clientUuid, setClientUuid] = useState(newUuid);
  const [lat, setLat] = useState("6.9147");
  const [lng, setLng] = useState("79.8728");
  const [category, setCategory] = useState("container");
  const [description, setDescription] = useState("");
  const [consent, setConsent] = useState(false);
  const [photo, setPhoto] = useState<File | null>(null);
  const [made, setMade] = useState<Made | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [check, setCheck] = useState<CheckState>({ needed: false });
  const [checkRound, setCheckRound] = useState(0); // a new widget after each send
  const signedIn = me?.role === "citizen";
  const waitingForCheck = !signedIn && check.needed && !check.token;

  function locate() {
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setLat(p.coords.latitude.toFixed(5));
        setLng(p.coords.longitude.toFixed(5));
      },
      () => setError("Your location could not be found. Type it in instead."),
    );
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.set("lat", lat);
    form.set("lng", lng);
    form.set("category", category);
    form.set("consent_pdpa", String(consent));
    form.set("client_uuid", clientUuid);
    if (description) form.set("description", description);
    if (photo) form.set("photo", photo);
    if (!signedIn && check.needed && check.token) form.set("captcha_token", check.token);
    try {
      setMade(await api<Made>("/reports", { method: "POST", body: form }));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
      setCheckRound((n) => n + 1); // the token is used up either way
    }
  }

  if (made) {
    return (
      <Card title="Report received">
        <p>
          Reference: <strong className="font-mono">{made.public_ref}</strong>
        </p>
        {made.private_token ? (
          <div className="my-2 rounded border border-amber-400 bg-amber-50 p-3">
            <p>
              Private code: <strong className="font-mono break-all">{made.private_token}</strong>
            </p>
            <p className="mt-1 text-sm">
              Keep it: it is shown only now, and we keep only a scrambled copy (a hash). With the
              reference and this code you can see what happens to your report.
            </p>
          </div>
        ) : (
          <p className="text-sm">This report had already been received; its code was shown then.</p>
        )}
        <p className="text-sm">
          {made.needs_manual_moh_confirm
            ? "The place is outside every MOH area, so an officer will route it by hand."
            : `Sent to MOH area ${made.routed_moh_id}.`}
        </p>
        {made.photo_blurred != null && (
          <p className="text-sm">
            {made.photo_blurred > 0
              ? `${made.photo_blurred} face(s) or number plate(s) were blurred in your photo before it was stored.`
              : "No faces or number plates were found in your photo. Blurring is automatic and can miss some."}
          </p>
        )}
        <div className="mt-3 flex gap-2">
          <Link href={`/track/?ref=${encodeURIComponent(made.public_ref)}`} className={button}>
            Track it
          </Link>
          <button
            type="button"
            className={secondary}
            onClick={() => {
              setMade(null);
              setClientUuid(newUuid());
              setConsent(false);
            }}
          >
            Report another
          </button>
        </div>
      </Card>
    );
  }

  return (
    <Card>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm text-slate-700">
          {me?.role === "citizen"
            ? `You are reporting as ${me.display_name}.`
            : "You are reporting without an account."}
        </p>
        <label className="block">
          <span className="font-medium">What did you see?</span>
          <br />
          <select className={input} value={category} onChange={(e) => setCategory(e.target.value)}>
            {Object.entries(CATEGORIES).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <fieldset>
          <legend className="font-medium">Where?</legend>
          <div className="flex flex-wrap items-end gap-2">
            <label>
              Latitude
              <br />
              <input className={input} value={lat} onChange={(e) => setLat(e.target.value)} inputMode="decimal" required />
            </label>
            <label>
              Longitude
              <br />
              <input className={input} value={lng} onChange={(e) => setLng(e.target.value)} inputMode="decimal" required />
            </label>
            <button type="button" className={secondary} onClick={locate}>
              Use my location
            </button>
          </div>
        </fieldset>
        <label className="block">
          <span className="font-medium">Photo (optional)</span>
          <br />
          <input type="file" accept="image/jpeg,image/png" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
          <span className="block text-sm text-slate-600">
            Hidden data in the photo (where and when it was taken, the phone) is removed, and faces
            and number plates are blurred, before it is stored. The blurring can miss some: try not
            to show people or vehicles.
          </span>
        </label>
        <label className="block">
          <span className="font-medium">Anything else (optional)</span>
          <br />
          <textarea className={`${input} w-full`} maxLength={500} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <label className="flex items-start gap-2">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} required />
          <span>
            I agree that this report, its place and photo are stored and used by health staff to deal
            with it (Personal Data Protection Act No. 9 of 2022).
          </span>
        </label>
        {!signedIn && <PersonCheck key={checkRound} onChange={setCheck} />}
        <button className={button} disabled={busy || waitingForCheck}>
          Send report
        </button>
        {waitingForCheck && <p className="text-sm text-slate-600">Complete the check above first.</p>}
        {error && <Alert kind="error">{error}</Alert>}
      </form>
    </Card>
  );
}
