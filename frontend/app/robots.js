const SITE = "https://contractiq-ten.vercel.app";

export default function robots() {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      // Pages reached from private email links (signing, invites, resets)
      disallow: ["/sign/", "/invite/", "/reset-password", "/verify-email"],
    },
    sitemap: `${SITE}/sitemap.xml`,
  };
}
