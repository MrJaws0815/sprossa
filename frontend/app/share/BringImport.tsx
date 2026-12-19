"use client";

import { useEffect, useRef } from "react";

/**
 * AP-08: Bring!-Import-Button.
 *
 * Das Widget-Script (`/widgets/import.js`) rendert vorhandene
 * `[data-bring-import]`-Elemente nur beim initialen DOM-Ready. Bei
 * server-gerenderten Seiten mit asynchronem Script kann das zu früh sein –
 * die offizielle Empfehlung ist dann der explizite Aufruf über
 * `window.bringwidgets.import.render(element, config)`.
 *
 * Dieses Bauteil wartet, bis das Script bereitsteht, und rendert den Button
 * in ein leeres <div>. Schlägt das Laden fehl (z. B. blockiert), zeigt es
 * einen normalen Link als Rückfallebene an.
 */
export default function BringImport({
  url,
  baseQuantity,
}: {
  url: string;
  baseQuantity: number;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    let fertig = false;
    const versucheRendern = () => {
      if (fertig) return true;
      const widget = (window as unknown as { bringwidgets?: { import?: { render?: (e: HTMLElement, c: Record<string, unknown>) => void } } })
        .bringwidgets;
      if (!widget?.import?.render) return false;
      widget.import.render(el, {
        url,
        language: "de",
        theme: "dark",
        baseQuantity: String(baseQuantity),
        requestedQuantity: String(baseQuantity),
      });
      fertig = true;
      return true;
    };

    if (versucheRendern()) return;
    const timer = window.setInterval(() => {
      if (versucheRendern()) window.clearInterval(timer);
    }, 400);
    const stop = window.setTimeout(() => window.clearInterval(timer), 8000);
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(stop);
    };
  }, [url, baseQuantity]);

  return (
    <div className="mt-4">
      <div ref={ref} />
      <noscript>
        <a href={url} className="text-sm underline">
          Rezept öffnen und in der Bring!-App importieren
        </a>
      </noscript>
    </div>
  );
}
