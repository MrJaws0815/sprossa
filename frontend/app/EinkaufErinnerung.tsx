"use client";

import { useEffect } from "react";
import { authHeaders, getApiBase } from "./lib/auth";

/**
 * L-01: Erinnerung an den Einkaufstag.
 *
 * Bewusst ohne Push-Server: Die Prüfung laeuft beim Öffnen der App. Ein
 * eigener Push-Dienst bräuchte Schlüssel, einen Endpunkt zum Speichern der
 * Abos und eine Einwilligung mehr - für "morgen ist Einkaufstag" ist das
 * unverhältnismäßig.
 *
 * Voraussetzung: Die Benachrichtigung wurde im Profil ausdrücklich erlaubt
 * (Notification.permission === "granted") und heute wurde noch nichts gemeldet.
 */
const MERKER = "sprossa_einkauf_erinnerung";

export default function EinkaufErinnerung() {
  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!("Notification" in window) || Notification.permission !== "granted") return;

    async function pruefen() {
      try {
        const r = await fetch(`${getApiBase()}/households`, { headers: authHeaders() });
        if (!r.ok) return;
        const haushalte = await r.json();
        const profil = (Array.isArray(haushalte) ? haushalte[0]?.dietary_profile : null) || {};
        const tage: string[] = profil.shopping_days || [];
        if (tage.length === 0) return;

        const morgen = new Date();
        morgen.setDate(morgen.getDate() + 1);
        const namen = ["sonntag", "montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag"];
        const morgenName = namen[morgen.getDay()];
        if (!tage.map((t) => String(t).toLowerCase()).includes(morgenName)) return;

        // Pro Kalendertag nur einmal
        const heute = new Date().toISOString().slice(0, 10);
        if (localStorage.getItem(MERKER) === heute) return;
        localStorage.setItem(MERKER, heute);

        const anmeldung = await navigator.serviceWorker?.ready;
        const text = "Morgen ist Einkaufstag – deine Liste liegt bereit.";
        if (anmeldung && "showNotification" in anmeldung) {
          await anmeldung.showNotification("Sprossa", {
            body: text,
            icon: "/favicon.svg",
            tag: "einkaufstag",
          });
        } else {
          new Notification("Sprossa", { body: text, icon: "/favicon.svg" });
        }
      } catch {
        /* still - eine verpasste Erinnerung darf die App nicht stoeren */
      }
    }

    pruefen();
  }, []);

  return null;
}
