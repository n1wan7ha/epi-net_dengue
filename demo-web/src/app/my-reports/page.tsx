import type { Metadata } from "next";
import { MyReports } from "@/components/MyReports";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "My reports" };

export default function Page() {
  return (
    <>
      <PageTitle title="My reports" intro="Reports you sent while signed in. No code is needed for these." />
      <MyReports />
    </>
  );
}
