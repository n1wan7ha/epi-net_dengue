import type { Metadata } from "next";
import { SignIn } from "@/components/SignIn";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Sign in" };

export default function Home() {
  return (
    <>
      <PageTitle
        title="EPI-NET health staff demo"
        intro="How MOH officers, Public Health Inspectors and the public could work with dengue forecasts. Every account, MOH area, report and inspection here is made up."
      />
      <SignIn />
    </>
  );
}
