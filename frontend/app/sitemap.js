const SITE = "https://contractiq-ten.vercel.app";

export default function sitemap() {
  return [
    { url: SITE, changeFrequency: "monthly", priority: 1 },
    { url: `${SITE}/register`, changeFrequency: "yearly", priority: 0.6 },
    { url: `${SITE}/login`, changeFrequency: "yearly", priority: 0.4 },
    { url: `${SITE}/privacy`, changeFrequency: "yearly", priority: 0.2 },
    { url: `${SITE}/terms`, changeFrequency: "yearly", priority: 0.2 },
  ];
}
