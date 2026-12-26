import type { Metadata } from "next";
import { ReportForm } from "@/components/ReportForm";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Report a breeding site" };

export default function Page() {
  return (
    <>
      <PageTitle
        title="Report a mosquito breeding site"
        intro="Water standing in containers, tyres, drains or building sites. The report goes to the MOH area that covers the place."
      />
      <ReportForm />
    </>
  );
}
