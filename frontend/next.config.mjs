/** @type {import('next').NextConfig} */

// Blocks other sites from framing ContractIQ (clickjacking on sign/approve
// buttons), stops MIME sniffing and keeps signing-link tokens out of Referer
// headers. The CSP only sets directives that can't break Next.js scripts or
// Google sign-in; a full script-src policy would need per-request nonces.
const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
  {
    key: "Content-Security-Policy",
    value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
  },
];

const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  // Routes from the old Vite app, so bookmarks and shared links keep working.
  async redirects() {
    return [
      { source: "/analysis", destination: "/contracts", permanent: true },
      { source: "/analysis/:id", destination: "/contracts/:id", permanent: true },
      { source: "/obligations/:id", destination: "/obligations", permanent: true },
    ];
  },
};

export default nextConfig;