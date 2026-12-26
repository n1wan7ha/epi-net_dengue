import type { NextConfig } from "next";

// A static site: plain files on a CDN keep working when any backend is down.
// Cache Components and Partial Prefetching do not work with a static export.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
