"use client";

import { useEffect } from "react";

/**
 * SPR-029: setzt den Seitentitel für Routen, in denen Next.js kein
 * `metadata`-Export zur Verfügung steht (z. B. not-found) oder in denen der
 * Titel von geladenen Daten abhängt (Rezeptname, Kalenderwoche).
 *
 * Bewusst clientseitig: ein zusätzliches <title>-Element im Body erzeugte
 * zwei Titel im Dokument (React 19 hängt es an, statt das Head-Element zu
 * ersetzen) – der Browser nimmt dann den ersten, also den falschen.
 */
export default function Seitentitel({ titel }: { titel: string }) {
  useEffect(() => {
    if (titel) document.title = titel;
  }, [titel]);
  return null;
}
