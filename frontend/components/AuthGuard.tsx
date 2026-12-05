"use client";

/**
 * Schützt die Dashboard-Seiten: ohne gültige Sitzung geht es zur Anmeldung.
 *
 * Befund 05.12.2026 (Handy-Test): Mit abgelaufener Sitzung zeigten die
 * Dashboard-Seiten ihren leeren Zustand ("Noch keine Pläne") statt zur
 * Anmeldung zu führen - für Nutzer sah es aus, als wären die Daten weg.
 */
import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { getApiBase } from "../app/lib/auth";

export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [geprueft, setGeprueft] = useState(false);

  useEffect(() => {
    let aktiv = true;
    fetch(`${getApiBase()}/auth/me`, { credentials: "include", cache: "no-store" })
      .then((res) => {
        if (!aktiv) return;
        if (res.status === 401) {
          const ziel = pathname && pathname !== "/dashboard" ? `?next=${encodeURIComponent(pathname)}` : "";
          router.replace(`/login${ziel}`);
          return;
        }
        setGeprueft(true);
      })
      .catch(() => setGeprueft(true)); // Netzfehler: Seite trotzdem zeigen

    return () => {
      aktiv = false;
    };
  }, [pathname, router]);

  if (!geprueft) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center text-sm text-sprossa-muted">
        Einen Moment …
      </div>
    );
  }
  return <>{children}</>;
}
