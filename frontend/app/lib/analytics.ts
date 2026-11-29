/**
 * T-04: Cookielose Produkt-Events.
 *
 * Kein Personenbezug, keine Cookies: nur Ereignisname und optionale Werte.
 * Fehlschlaege sind bewusst still - Analytics darf die App nie blockieren.
 */
export function trackEvent(event: string, props?: Record<string, unknown>) {
  if (typeof window === "undefined") return;
  try {
    fetch("/api/v1/track/event", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event, props: props ?? {} }),
      keepalive: true,
    }).catch(() => {});
  } catch {
    /* still */
  }
}
