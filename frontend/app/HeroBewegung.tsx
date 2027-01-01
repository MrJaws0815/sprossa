"use client";

import { useEffect } from "react";

/**
 * Tiefenbewegung im Einstieg (LP-25).
 *
 * Die Teller liegen auf Ebenen mit unterschiedlichem `data-k`. Beim Scrollen
 * verschieben sie sich minimal gegenläufig — Parallaxe, wie im Entwurf.
 * Nur im ersten Bildschirm (bis 1000 px), auf Touchgeräten gar nicht, und
 * bei `prefers-reduced-motion` ebenfalls nicht: Bewegung ist Beiwerk.
 */
export default function HeroBewegung() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (window.matchMedia("(pointer: coarse)").matches) return;

    const ebenen = Array.from(document.querySelectorAll<HTMLElement>(".tiefe"));
    if (ebenen.length === 0) return;

    let laeuft = 0;
    const bewegen = () => {
      if (laeuft) return;
      laeuft = requestAnimationFrame(() => {
        laeuft = 0;
        const y = Math.min(window.scrollY, 1000);
        for (const e of ebenen) {
          e.style.transform = `translateY(${(y * Number(e.dataset.k ?? 0)).toFixed(1)}px)`;
        }
      });
    };

    bewegen();
    window.addEventListener("scroll", bewegen, { passive: true });
    return () => {
      window.removeEventListener("scroll", bewegen);
      if (laeuft) cancelAnimationFrame(laeuft);
    };
  }, []);

  return null;
}
