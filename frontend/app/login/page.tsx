"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { cacheLeeren } from "../lib/auth";

const API = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setMsg(""); setLoading(true);
    try {
      const r = await fetch(`${API}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        // Nicht jeder Fehler ist ein falsches Passwort. Vorher stand hier
        // pauschal "E-Mail oder Passwort stimmen nicht" - auch bei der
        // 15-Minuten-Sperre nach zu vielen Versuchen. Wer sich dann
        // mehrfach neu anmeldet, verlaengert die Sperre und sucht den
        // Fehler beim Passwort.
        if (r.status === 429) {
          setMsg("⏳ " + (d.detail || "Zu viele Versuche. Bitte in 15 Minuten erneut versuchen."));
        } else if (r.status >= 500) {
          setMsg("⚠️ Der Server hat gerade ein Problem. Bitte in ein paar Minuten erneut versuchen.");
        } else {
          setMsg("❌ E-Mail oder Passwort stimmen nicht.");
        }
        return; // ← setLoading(false) in finally
      }
      const d = await r.json();

      // B-08: Ein Konto ohne Haushalt/Profil gehoert ins Onboarding - sonst
      // landet der neue Nutzer auf einem leeren Dashboard und findet den
      // Einstieg nicht.
      // AuthGuard schickt ?next=/dashboard/plan mit - nach dem Login dorthin
      // zurueck statt immer aufs Dashboard. Nur interne Pfade zulassen.
      const gewuenscht = new URLSearchParams(window.location.search).get("next");
      const sicher = (k: string | null): k is string =>
        !!k && k.startsWith("/") && !k.startsWith("//") && !k.startsWith("/login");
      let ziel = sicher(gewuenscht) ? gewuenscht : "/dashboard";
      try {
        const h = await fetch(`${API}/households`, {
          credentials: "include",
          headers: d?.access_token ? { Authorization: `Bearer ${d.access_token}` } : {},
        });
        if (h.ok) {
          const liste = await h.json();
          if (!Array.isArray(liste) || liste.length === 0) ziel = "/onboarding";
        }
      } catch {
        // Bei Netzfehler Dashboard: dort prueft der Guard erneut.
      }
      // Kontowechsel im selben Browser: alten Offline-Cache nicht mitnehmen.
      cacheLeeren();
      window.location.href = ziel;
    } catch (e: any) {
      setMsg("❌ Anmeldung fehlgeschlagen. Bitte Verbindung prüfen.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md mt-16 px-4">
      <h1 className="font-display text-3xl font-bold text-sprossa-ink mb-1">Anmelden</h1>
      <p className="mb-8 text-sprossa-muted">Gib deine Daten ein, um fortzufahren.</p>

      <form onSubmit={handleLogin} className="space-y-4 w-full">
        <div>
          <label htmlFor="login-email" className="block mb-1 text-sm font-semibold text-sprossa-ink">E-Mail</label>
          <input id="login-email" type="email" value={email} name="email" autoComplete="email"
            onChange={e => setEmail(e.target.value)}
            className="w-full rounded-xl border-2 border-sprossa-muted/20 bg-white px-4 py-3 text-sprossa-ink text-base"
            placeholder="ich@familie.de" required />
        </div>
        <div>
          <label htmlFor="login-password" className="block mb-1 text-sm font-semibold text-sprossa-ink">Passwort</label>
          <div className="relative">
            <input id="login-password" type={showPassword ? "text" : "password"} value={password}
              name="password" autoComplete="current-password"
              onChange={e => setPassword(e.target.value)}
              className="w-full rounded-xl border-2 border-sprossa-muted/20 bg-white px-4 py-3 pr-12 text-sprossa-ink text-base"
              placeholder="******" required minLength={8} />
            <button type="button" onClick={() => setShowPassword(!showPassword)}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-lg cursor-pointer"
              aria-label={showPassword ? "Passwort verbergen" : "Passwort anzeigen"}>
              {showPassword ? "🙈" : "👁"}
            </button>
          </div>
        </div>

        {msg && (
          <div className="rounded-lg border border-sprossa-error/20 bg-sprossa-error/5 px-4 py-3 text-sm text-sprossa-error font-medium">
            {msg}
          </div>
        )}

        <div className="text-right mt-1">
          <a href="/forgot-password" className="text-sm text-sprossa-muted underline">Passwort vergessen?</a>
        </div>

        <button type="submit" disabled={loading}
          className="w-full rounded-xl bg-sprossa-green px-4 py-3 font-bold text-white text-base hover:bg-sprossa-dark disabled:opacity-60">
          {loading ? "Einen Moment …" : "Anmelden"}
        </button>
      </form>

      <p className="mt-6 text-sm text-center text-sprossa-muted">
        Noch kein Konto? <a href="/register" className="font-semibold text-sprossa-green underline">Registrieren</a>
      </p>

    </div>
  );
}