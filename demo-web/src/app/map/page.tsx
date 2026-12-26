import type { Metadata } from "next";
import { DemoMap } from "@/components/DemoMap";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Map" };

export default function Page() {
  return (
    <>
      <PageTitle
        title="Map"
        intro="[FORECAST] Districts coloured by the real public forecast. Report counts on a 500 m grid are mock data, and a square shows only with at least 5 reports, so no single house can be picked out."
      />
      <DemoMap />
    </>
  );
}
