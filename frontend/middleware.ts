import { NextRequest, NextResponse } from "next/server";

/**
 * SPR-032: CSP mit Nonce statt `'unsafe-inline'`.
 *
 * Vorher stand die Policy statisch in `next.config.ts` (`script-src 'self'
 * 'unsafe-inline'`). Damit war XSS-Schutz praktisch aus: jedes eingeschleuste
 * Inline-Script durfte laufen.
 *
 * Jetzt erzeugt die Middleware pro Request eine Nonce, schickt sie als
 * `x-nonce` an die App und setzt die Policy selbst. Next.js liest die
 * `Content-Security-Policy` aus den Request-Headern und stempelt dieselbe
 * Nonce an seine eigenen Inline-Scripts (Bootstrap/Streaming-Chunks) – das ist
 * der von Next dokumentierte Weg, siehe
 * https://nextjs.org/docs/app/guides/content-security-policy
 *
 * `'strict-dynamic'` erlaubt Skripten, die von einem vertrauenswürdigen
 * (genoncten) Script nachgeladen werden – nötig, weil Next seine Chunks per
 * Script-Loader nachzieht, ohne dass sie einzeln eine Nonce tragen.
 *
 * Restlücke (bewusst, dokumentiert): `'unsafe-eval'` bleibt in der
 * Entwicklungsumgebung erlaubt, weil der Webpack-Dev-Server/HMR seinen Code
 * per `eval` auswertet. Im Produktions-Build fällt es weg. `style-src` behält
 * `'unsafe-inline'`, weil React `style`-Attribute setzt; das ist kein
 * Script-Ausführungsvektor.
 */
export function middleware(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const isDev = process.env.NODE_ENV !== "production";

  const apiOrigin = (() => {
    try {
      const url = process.env.NEXT_PUBLIC_API_URL;
      return url ? new URL(url).origin : "";
    } catch {
      return "";
    }
  })();
  const devOrigins = isDev
    ? " http://127.0.0.1:8100 http://localhost:8100 http://192.168.178.188:8100"
    : "";

  // AP-08: Die öffentlichen Share-Seiten laden das Bring!-Import-Widget von
  // platform.getbring.com. Das Script wird von uns mit der Request-Nonce
  // ausgeliefert (siehe /share/*-Seiten), `strict-dynamic` erlaubt ihm dann
  // seine eigenen Buttons/Requests. `connect-src` muss die Bring!-API
  // zusätzlich explizit nennen – fetch/XHR fällt nicht unter script-src.
  const istShareSeite = request.nextUrl.pathname.startsWith("/share/");
  const bringConnect = istShareSeite
    ? " https://api.getbring.com https://platform.getbring.com"
    : "";
  const bringImg = istShareSeite ? " https://platform.getbring.com https://cdn.getbring.com" : "";

  const scriptSrc = [
    "'self'",
    `'nonce-${nonce}'`,
    "'strict-dynamic'",
    ...(isDev ? ["'unsafe-eval'"] : []),
  ].join(" ");

  const csp = [
    "default-src 'self'",
    `script-src ${scriptSrc}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:" + bringImg,
    "font-src 'self' data:",
    `connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ""}${devOrigins}${bringConnect}`,
    "worker-src 'self' blob:",
    "manifest-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ].join("; ");

  const headerName =
    process.env.CSP_ENFORCE === "1"
      ? "Content-Security-Policy"
      : "Content-Security-Policy-Report-Only";

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  // Next liest die Policy aus dem Request, um die Nonce an seine Scripts zu
  // hängen – deshalb hier zusätzlich als Request-Header setzen.
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set(headerName, csp);
  return response;
}

export const config = {
  matcher: [
    /*
     * Alle Seiten, aber keine statischen Assets: dort ist eine CSP ohne
     * Nonce nur Rauschen, und `_next/static`-Chunks werden über den
     * Script-Loader ohnehin mit der Nonce des Dokuments geladen.
     */
    "/((?!_next/static|_next/image|favicon.ico|fonts/|food/|media/|sw.js).*)",
  ],
};
