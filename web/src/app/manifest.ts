import type { MetadataRoute } from "next";

export const dynamic = "force-static";

/** Lets phones install the site as an app; the service worker (public/sw.js) keeps it working offline. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "EPI-NET Dengue",
    short_name: "EPI-NET",
    description:
      "Weekly dengue forecasts for Sri Lanka's 25 districts, in Sinhala, Tamil and English. ඩෙංගු පුරෝකථන. டெங்கு முன்னறிவிப்பு.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#ffffff",
    theme_color: "#0e3d7e",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
