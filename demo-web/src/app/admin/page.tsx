import type { Metadata } from "next";
import { AdminConsole } from "@/components/AdminConsole";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Bulletins, models and audit" };

export default function Page() {
  return (
    <>
      <PageTitle
        title="Bulletins, models and audit log"
        intro="Upload a weekly NDCU bulletin by hand when automatic collection misses it. The same file is never stored twice (it is recognised by its SHA-256 fingerprint)."
      />
      <AdminConsole />
    </>
  );
}
