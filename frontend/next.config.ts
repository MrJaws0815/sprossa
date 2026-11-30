import { type NextConfig } from "next";

/**
 * Zwei Build-Modi:
 * 1. Standalone (Default) – Testinstanz/Dev-Container, schreibt nach `.next`.
 * 2. Landing-Build (`LANDING_BUILD=1`) – statische Produktions-Landingpage, schreibt in
 *    das separate `distDir` `.next-build`, damit der root-owned `.next` des laufenden
 *    Dev-Containers unangetastet bleibt. `scripts/build_landing.sh` setzt daraus die
 *    Landingpage zusammen, `scripts/deploy_landing.sh` schiebt sie nach Produktion.
 */
const isLandingBuild = process.env.LANDING_BUILD === "1";

const nextConfig: NextConfig = {
  output: "standalone",
  ...(isLandingBuild ? { distDir: ".next-build" } : {}),
  // B-15/S-09: Security-Header.
  // Die CSP startet als Report-Only: sie blockiert nichts, Browser melden
  // Verstoesse in die Konsole. Mit CSP_ENFORCE=1 wird derselbe Policy-Text
  // als erzwingende Policy ausgeliefert (nach 1-2 Tagen ohne Verstoesse).
  // Inline-Styles/Scripts bleiben erlaubt (Next.js injiziert beides, React
  // setzt style-Attribute); 'unsafe-eval' nur ausserhalb des Prod-Builds.
  async headers() {
    const apiOrigin = (() => {
      try {
        const url = process.env.NEXT_PUBLIC_API_URL;
        return url ? new URL(url).origin : "";
      } catch {
        return "";
      }
    })();
    const devOrigins =
      process.env.NODE_ENV === "production"
        ? ""
        : " http://127.0.0.1:8100 http://localhost:8100 http://192.168.178.188:8100";
    const scriptSrc =
      process.env.NODE_ENV === "production"
        ? "'self' 'unsafe-inline'"
        : "'self' 'unsafe-inline' 'unsafe-eval'";
    const csp = [
      "default-src 'self'",
      `script-src ${scriptSrc}`,
      "style-src 'self' 'unsafe-inline'",
      "img-src 'self' data: blob:",
      "font-src 'self' data:",
      `connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ""}${devOrigins}`,
      "worker-src 'self' blob:",
      "manifest-src 'self'",
      "frame-ancestors 'none'",
      "base-uri 'self'",
      "form-action 'self'",
      "object-src 'none'",
    ].join("; ");
    const cspHeader = process.env.CSP_ENFORCE === "1"
      ? "Content-Security-Policy"
      : "Content-Security-Policy-Report-Only";

    const securityHeaders = [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      {
        key: "Permissions-Policy",
        value: "camera=(), microphone=(), geolocation=(), payment=()",
      },
      {
        key: "Strict-Transport-Security",
        value: "max-age=31536000; includeSubDomains",
      },
      { key: cspHeader, value: csp },
    ];
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  rewrites: async () => {
    const upstream = process.env.BACKEND_UPSTREAM_URL;
    if (upstream) {
      console.log(`[Sprossa-Rewrite] API-Upstream: ${upstream}`);
      return [
        { source: "/api/:path*", destination: `${upstream}/api/:path*` },
      ];
    }
    return [];
  },
};

export default nextConfig;