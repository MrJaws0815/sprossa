/*
 * L-01: Service Worker für die Einkaufsliste.
 *
 * Zweck: Im Supermarkt ist der Empfang oft weg (Keller, Stahlbeton). Die
 * Einkaufsliste muss dann lesbar bleiben und das Abhaken muss trotzdem
 * funktionieren. Abgehakt wird ohnehin lokal (localStorage).
 *
 * BEFUND 08.12.2026 – der alte Worker hat *jede* GET-Antwort cache-first
 * ausgeliefert, auch /api/v1/auth/me und /api/v1/households. Nach dem Wechsel
 * von Konto A auf Konto B (gleicher Browser) zeigte die App deshalb weiter die
 * Daten von A: Das Profil zeigte fremde Einstellungen, die Sitzung wirkte
 * "nicht umgestellt". Der Cache war nur nach URL geschlüsselt, nie nach Nutzer.
 *
 * Regel seitdem:
 * - API-Antworten (ausser Einkaufsliste) gehen NIE durch den Cache.
 * - Einkaufsliste: network-first, Fallback nur als Offline-Notnagel.
 * - Beim Abmelden wird der Cache geleert (Cache.put mit Request-URL als Key).
 * - CACHE-Version hochziehen, damit alte Einträge beim Aktivieren verschwinden.
 */

const CACHE = "sprossa-v2";
const OFFLINE_SEITEN = ["/dashboard/grocery"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(OFFLINE_SEITEN).catch(() => {})),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

// Die Seite kann den Cache leeren lassen (Logout, Kontowechsel).
self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "CACHE_LEEREN") {
    event.waitUntil(
      caches.keys().then((keys) => Promise.all(keys.map((k) => caches.delete(k)))),
    );
  }
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // API: Einkaufsliste darf offline aus dem Cache kommen, alles andere nie.
  if (url.pathname.startsWith("/api/")) {
    if (url.pathname.startsWith("/api/v1/grocery")) {
      event.respondWith(
        fetch(request)
          .then((antwort) => {
            if (antwort.ok) {
              const kopie = antwort.clone();
              caches.open(CACHE).then((c) => c.put(request, kopie));
            }
            return antwort;
          })
          .catch(() => caches.match(request).then((treffer) => treffer || Response.error())),
      );
    }
    return; // nutzerspezifische API-Antworten: never cache
  }

  // App-Shell (HTML-Dokumente): network-first, Offline-Fallback auf die Liste.
  if (request.mode === "navigate" || request.destination === "document") {
    event.respondWith(
      fetch(request).catch(() =>
        caches.match(request).then((treffer) => treffer || caches.match("/dashboard/grocery")),
      ),
    );
    return;
  }

  // Statische Dateien (JS/CSS/Bilder): cache-first ist hier unbedenklich.
  if (url.pathname.startsWith("/_next/static/") || /\.(css|js|png|jpg|jpeg|svg|webp|woff2?)$/.test(url.pathname)) {
    event.respondWith(
      caches.match(request).then((treffer) => {
        const netz = fetch(request)
          .then((antwort) => {
            if (antwort.ok) {
              const kopie = antwort.clone();
              caches.open(CACHE).then((c) => c.put(request, kopie));
            }
            return antwort;
          })
          .catch(() => treffer);
        return treffer || netz;
      }),
    );
    return;
  }
  // Alles andere: unverändert durchreichen.
});
