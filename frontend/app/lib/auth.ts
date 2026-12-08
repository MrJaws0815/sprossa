export const TOKEN_KEY = "sprossa_token";

export function authHeaders(): Record<string, string> {
  return {}; // httpOnly-Cookie wird automatisch vom Browser gesendet
}

export function getApiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "/api/v1";
}

/**
 * Leert den Offline-Cache des Service Workers.
 *
 * Befund 08.12.2026: Der Worker hat früher alle GET-Antworten (auch
 * /auth/me und /households) zwischengespeichert. Nach einem Kontowechsel im
 * selben Browser zeigte die App deshalb weiter die Daten des vorherigen
 * Nutzers. Bei Login und Logout wird der Cache daher aktiv geleert.
 */
export function cacheLeeren(): void {
  try {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.controller?.postMessage({ type: "CACHE_LEEREN" });
      navigator.serviceWorker
        .getRegistration?.()
        .then((reg) => reg?.active?.postMessage({ type: "CACHE_LEEREN" }))
        .catch(() => {});
    }
  } catch {
    /* Service Worker nicht verfügbar - dann gibt es auch keinen Cache */
  }
  try {
    if (typeof caches !== "undefined") {
      caches
        .keys()
        .then((keys) => Promise.all(keys.map((k) => caches.delete(k))))
        .catch(() => {});
    }
  } catch {
    /* Cache API gesperrt (Privatmodus) */
  }
}
