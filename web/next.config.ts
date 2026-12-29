import type { NextConfig } from "next";

// Every page is made in advance. The home page is made again at most once an hour, so its first
// HTML holds the newest forecast; if that fails, the last good page stays up.
const nextConfig: NextConfig = {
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
