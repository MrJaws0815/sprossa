/*
 * L-01: Service Worker für die Einkaufsliste.
 *
 * Zweck: Im Supermarkt ist der Empfang oft weg (Keller, Stahlbeton). Die
 * Einkaufsliste muss dann lesbar bleiben und das Abhaken muss trotzdem
 * funktionieren. Abgehakt wird ohnehin lokal (localStorage) - der Service
 * Worker stellt die Liste selbst bereit.
 *
 * Strategie:
 * - API-Antworten der Einkaufsliste: network-first, Fallback auf den letzten
 *   Cache-Stand (frische Daten gewinnen, solange Netz da ist).
 * - App-Shell (HTML/JS/CSS): stale-while-revalidate.
 * - Alles andere: durchreichen, nichts kaputt machen.
 */

const CACHE = "sprossa-v1";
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

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Einkaufslisten-API: erst Netz, sonst letzter Stand
  if (url.pathname.startsWith("/api/v1/grocery")) {
    event.respondWith(
      fetch(request)
        .then((antwort) => {
          const kopie = antwort.clone();
          caches.open(CACHE).then((c) => c.put(request, kopie));
          return antwort;
        })
        .catch(() => caches.match(request)),
    );
    return;
  }

  // App-Shell
  if (request.mode === "navigate" || request.destination === "document") {
    event.respondWith(
      fetch(request)
        .then((antwort) => {
          const kopie = antwort.clone();
          caches.open(CACHE).then((c) => c.put(request, kopie));
          return antwort;
        })
        .catch(() => caches.match(request).then((treffer) => treffer || caches.match("/dashboard/grocery"))),
    );
    return;
  }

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
});
