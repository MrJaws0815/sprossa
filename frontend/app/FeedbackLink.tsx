"use client";

import { useEffect, useState } from "react";
import { getApiBase } from "./lib/auth";

/**
 * Zentraler Feedback-Zugang als Kontaktformular.
 *
 * Früher ein mailto-Link: Der Nutzer landete im Mailprogramm, viele brachen
 * dort ab, und die Nachricht war nur im Postfach auffindbar. Jetzt geht sie
 * direkt aus der App raus — gespeichert und zusätzlich per Mail verschickt.
 *
 * Kontext (Bereich, Seite) wird automatisch mitgeschickt, damit eine
 * Rückfrage ohne Nachfassen möglich ist.
 *
 * Schutz: Honeypot-Feld (unsichtbar), Rate-Limit serverseitig.
 */

type Variante = "header" | "inline" | "floating";

const KATEGORIEN = [
  ["allgemein", "Allgemeines"],
  ["fehler", "Etwas funktioniert nicht"],
  ["idee", "Idee oder Wunsch"],
  ["rezept", "Rezept / Plan"],
  ["abrechnung", "Konto & Abrechnung"],
] as const;

export default function FeedbackLink({
  kontext,
  variante = "inline",
  detail,
}: {
  /** Kurzer Ort, z. B. "Dashboard" oder "Einkaufsliste" */
  kontext: string;
  variante?: Variante;
  /** Optionaler Zusatz (z. B. Plan-Monat), landet im Kontext */
  detail?: string;
}) {
  const [offen, setOffen] = useState(false);
  const [seite, setSeite] = useState("");
  const [text, setText] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [kategorie, setKategorie] = useState("allgemein");
  const [honig, setHonig] = useState("");
  const [laeuft, setLaeuft] = useState(false);
  const [fertig, setFertig] = useState(false);
  const [fehler, setFehler] = useState("");

  useEffect(() => {
    setSeite(window.location.pathname);
  }, []);

  useEffect(() => {
    if (!offen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOffen(false);
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [offen]);

  async function absenden(e: React.FormEvent) {
    e.preventDefault();
    if (text.trim().length < 5) {
      setFehler("Bitte beschreibe kurz, worum es geht.");
      return;
    }
    setLaeuft(true);
    setFehler("");
    try {
      const r = await fetch(`${getApiBase()}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text.trim(),
          name: name.trim() || null,
          email: email.trim() || null,
          category: kategorie,
          context: [kontext, detail, seite].filter(Boolean).join(" · ") || null,
          website: honig,
        }),
      });
      if (r.status === 429) {
        setFehler("Zu viele Nachrichten in kurzer Zeit. Bitte später erneut versuchen.");
        return;
      }
      if (!r.ok) {
        setFehler("Das hat nicht geklappt. Bitte später erneut versuchen.");
        return;
      }
      setFertig(true);
      setText("");
      setName("");
      setEmail("");
    } catch {
      setFehler("Keine Verbindung. Bitte später erneut versuchen.");
    } finally {
      setLaeuft(false);
    }
  }

  function schliessen() {
    setOffen(false);
    setFertig(false);
    setFehler("");
  }

  const styles: Record<Variante, string> = {
    header:
      "rounded-lg px-3 py-2 text-sm font-bold text-sprossa-muted hover:bg-sprossa-sage hover:text-sprossa-green",
    inline:
      "rounded-xl border-2 border-sprossa-ink/10 bg-white px-4 py-3 text-sm font-bold text-sprossa-green hover:border-sprossa-green/40 hover:bg-sprossa-sage/40",
    floating:
      "fixed bottom-5 right-5 z-40 rounded-full bg-sprossa-green px-5 py-3 text-sm font-bold text-white shadow-[0_8px_24px_rgba(38,48,43,0.18)] hover:bg-sprossa-dark",
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOffen(true)}
        className={`inline-flex items-center gap-2 no-underline transition-colors ${styles[variante]}`}
        title="Feedback senden"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path
            d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5Z"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        Feedback
      </button>

      {offen && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-sprossa-ink/40 p-4 sm:items-center"
          onClick={(e) => {
            if (e.target === e.currentTarget) schliessen();
          }}
        >
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            {fertig ? (
              <div className="text-center">
                <p className="text-lg font-bold text-sprossa-green">Danke, ist angekommen.</p>
                <p className="mt-2 text-sm text-sprossa-muted">
                  Wir lesen jede Nachricht. Wenn du eine Adresse hinterlassen hast, melden wir uns.
                </p>
                <button
                  type="button"
                  onClick={schliessen}
                  className="mt-5 rounded-xl bg-sprossa-green px-5 py-2.5 text-sm font-bold text-white"
                >
                  Schließen
                </button>
              </div>
            ) : (
              <form onSubmit={absenden}>
                <div className="flex items-start justify-between">
                  <h2 className="text-lg font-bold text-sprossa-ink">Was ist dir aufgefallen?</h2>
                  <button
                    type="button"
                    onClick={schliessen}
                    aria-label="Schließen"
                    className="rounded-lg px-2 text-xl leading-none text-sprossa-muted hover:text-sprossa-ink"
                  >
                    ×
                  </button>
                </div>
                <p className="mt-1 text-xs text-sprossa-muted">
                  Bereich: {kontext}
                  {detail ? ` · ${detail}` : ""}
                </p>

                <label className="mt-4 block text-sm font-bold text-sprossa-ink" htmlFor="fb-kat">
                  Worum geht es?
                </label>
                <select
                  id="fb-kat"
                  value={kategorie}
                  onChange={(e) => setKategorie(e.target.value)}
                  className="mt-1 w-full rounded-xl border-2 border-sprossa-ink/10 px-3 py-2 text-sm"
                >
                  {KATEGORIEN.map(([wert, label]) => (
                    <option key={wert} value={wert}>{label}</option>
                  ))}
                </select>

                <label className="mt-3 block text-sm font-bold text-sprossa-ink" htmlFor="fb-text">
                  Nachricht
                </label>
                <textarea
                  id="fb-text"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  rows={5}
                  maxLength={4000}
                  required
                  className="mt-1 w-full rounded-xl border-2 border-sprossa-ink/10 px-3 py-2 text-sm"
                  placeholder="Beschreib kurz, was du gesehen hast oder was besser wäre."
                />

                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-sm font-bold text-sprossa-ink" htmlFor="fb-name">
                      Name <span className="font-normal text-sprossa-muted">(optional)</span>
                    </label>
                    <input
                      id="fb-name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      maxLength={120}
                      className="mt-1 w-full rounded-xl border-2 border-sprossa-ink/10 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-bold text-sprossa-ink" htmlFor="fb-mail">
                      E-Mail <span className="font-normal text-sprossa-muted">(optional)</span>
                    </label>
                    <input
                      id="fb-mail"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      maxLength={255}
                      className="mt-1 w-full rounded-xl border-2 border-sprossa-ink/10 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                {/* Honeypot: für Menschen unsichtbar, Bots füllen es aus */}
                <input
                  type="text"
                  value={honig}
                  onChange={(e) => setHonig(e.target.value)}
                  tabIndex={-1}
                  autoComplete="off"
                  aria-hidden="true"
                  style={{ position: "absolute", left: "-9999px", height: 0, width: 0 }}
                />

                {fehler && <p className="mt-3 text-sm text-red-600">{fehler}</p>}

                <div className="mt-5 flex items-center justify-between gap-3">
                  <p className="text-xs text-sprossa-muted">
                    Wir nutzen deine Angaben nur zur Bearbeitung.
                  </p>
                  <button
                    type="submit"
                    disabled={laeuft}
                    className="rounded-xl bg-sprossa-green px-5 py-2.5 text-sm font-bold text-white disabled:opacity-60"
                  >
                    {laeuft ? "Wird gesendet …" : "Absenden"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </>
  );
}
