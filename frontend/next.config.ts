import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";
const onVercel = process.env.VERCEL === "1";
const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();

// A hosted build without an API address would silently call the visitor's own computer: refuse to build it.
if (onVercel && !configured?.startsWith("https://")) {
  throw new Error("Set NEXT_PUBLIC_API_BASE_URL to the https:// address of the Substantia API before deploying.");
}
const apiOrigin = new URL(configured || "http://127.0.0.1:8000").origin;

/**
 * The browser may only talk to this site and the configured API. Pages are prerendered, so a per-request nonce
 * isn't possible and Next.js's own inline scripts need 'unsafe-inline'; everything else is closed.
 */
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self'",
  `connect-src 'self' ${apiOrigin}${isDev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          ...(onVercel ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }] : []),
        ],
      },
    ];
  },
  // Addresses from the previous version. Query strings (market, ticker) carry over.
  async redirects() {
    return [
      { source: "/explorer", destination: "/", permanent: false },
      { source: "/assessment", destination: "/company", permanent: false },
      { source: "/claims", destination: "/company?view=claims", permanent: false },
      { source: "/history", destination: "/saved", permanent: false },
    ];
  },
};

export default nextConfig;
