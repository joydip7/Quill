import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  devIndicators: false,
  // The browser only ever talks to this site, so the sign-in cookie stays first-party.
  rewrites: async () => [
    {
      source: "/api/:path*",
      destination: `${process.env.API_URL ?? "http://localhost:8000"}/:path*`,
    },
  ],
  experimental: { proxyTimeout: 90_000 },
};

export default nextConfig;
