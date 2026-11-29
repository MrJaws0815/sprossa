"use client";

import { useEffect, useState } from "react";
import { WifiOff } from "lucide-react";

/**
 * L-01: Registriert den Service Worker und zeigt an, wenn kein Netz da ist.
 *
 * Ohne diesen Hinweis wundert sich niemand, warum die Liste nicht aktualisiert
 * wird - er erklaert, dass Abgehaktes trotzdem gespeichert ist.
 */
export default function ServiceWorker() {
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        /* Registrierung darf fehlschlagen - die App funktioniert auch ohne */
      });
    }
    const aktualisiere = () => setOffline(!navigator.onLine);
    aktualisiere();
    window.addEventListener("online", aktualisiere);
    window.addEventListener("offline", aktualisiere);
    return () => {
      window.removeEventListener("online", aktualisiere);
      window.removeEventListener("offline", aktualisiere);
    };
  }, []);

  if (!offline) return null;

  return (
    <div
      role="status"
      className="fixed inset-x-0 top-0 z-50 flex items-center justify-center gap-2 bg-sprossa-ink px-4 py-2 text-sm text-white"
    >
      <WifiOff className="size-4 shrink-0" aria-hidden="true" />
      Kein Netz. Die Einkaufsliste bleibt lesbar, Abgehaktes wird gespeichert.
    </div>
  );
}
