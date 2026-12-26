import type { NextConfig } from "next";

// Track B demo: built into plain files that FastAPI serves at /demo/, behind the demo
// password. Never deployed to Vercel. Cache Components and Partial Prefetching are off
// because they need a running Next.js server, and a static export has none.
const nextConfig: NextConfig = {
  output: "export",
  basePath: "/demo",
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