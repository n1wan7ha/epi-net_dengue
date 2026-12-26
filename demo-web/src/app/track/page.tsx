import type { Metadata } from "next";
import { Suspense } from "react";
import { TrackForm } from "@/components/TrackForm";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Track a report" };

export default function Page() {
  return (
    <>
      <PageTitle title="Track a report" intro="Use the reference and the private code you were given." />
      <Suspense>
        <TrackForm />
      </Suspense>
    </>
  );
}
