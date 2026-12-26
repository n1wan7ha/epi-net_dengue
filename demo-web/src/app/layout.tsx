import type { Metadata } from "next";
import { Nav } from "@/components/Nav";
import { Watermark } from "@/components/Watermark";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "EPI-NET demo", template: "%s · EPI-NET demo" },
  description: "Track B demonstration for the viva. Mock data only. Not for operational use.",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900">
        <Watermark />
        <Nav />
        <main className="mx-auto max-w-5xl p-4">{children}</main>
      </body>
    </html>
  );
}