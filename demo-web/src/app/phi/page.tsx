import type { Metadata } from "next";
import { PhiTasks } from "@/components/PhiTasks";
import { PageTitle } from "@/components/ui";

export const metadata: Metadata = { title: "My tasks" };

export default function Page() {
  return (
    <>
      <PageTitle
        title="My inspection tasks"
        intro="Record an inspection even with no signal: it waits on this device and is sent when the connection is back. Sending twice never makes two records."
      />
      <PhiTasks />
    </>
  );
}
