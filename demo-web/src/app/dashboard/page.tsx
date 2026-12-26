import type { Metadata } from "next";
import { Triage } from "@/components/Triage";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "MOH triage" };

export default function Page() {
  return (
    <>
      <PageTitle
        title="Breeding-site reports to deal with"
        intro="Reports of the same kind within 50 m and 7 days are grouped into one site. Unchecked sites are escalated after 48, 72 and 96 hours."
      />
      <Triage />
    </>
  );
}
