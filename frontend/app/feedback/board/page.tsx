"use client";

import { useCallback, useEffect, useState } from "react";
import { getApiBase } from "../../lib/auth";

/**
 * Interne Board-Verwaltung: Status eines Eintrags ändern oder löschen.
 *
 * Zugang über den internen Dashboard-Zugang (HTTP Basic). Die Zugangsdaten
 * leben nur im React-State dieser Seite und werden bei jeder Änderung
 * mitgeschickt – der Server prüft sie (401 ohne gültige Daten). Bewusst
 * NICHT im sessionStorage (SPR-031): dort standen sie als Klartext und
 * überlebten einen Reload. Kein Passwort im Code.
 */

type Status =
  | "waitlist"
  | "backlog"
  | "design"
  | "development"
  | "test"
  | "ready"
  | "released";

type Item = {
  id: string;
  title: string;
  description: string | null;
  type: string;
  status: Status;
  author_name: string | null;
  created_at: string | null;
  votes_up: number;
  votes_down: number;
  score: number;
};

const STATUS_LABEL: Record<Status, string> = {
  waitlist: "Warteliste",
  backlog: "Backlog",
  design: "Design",
  development: "Entwicklung",
  test: "Test",
  ready: "Ready for Deploy",
  released: "Released",
};

export default function FeedbackBoardAdmin() {
  // SPR-031: kein vorbelegter Benutzername („sprossa") mehr – der verriet die
  // halbe Zugangskombination an jeden, der die Seite öffnete.
  const [user, setUser] = useState("");
  const [pass, setPass] = useState("");
  const [angemeldet, setAngemeldet] = useState(false);
  const [items, setItems] = useState<Item[]>([]);
  const [fehler, setFehler] = useState("");
  const [status, setStatus] = useState("");
  // SPR-031: Lockout nach mehreren Fehlversuchen (Client-Seite; das echte
  // Rate-Limit gehört in die API – siehe docs/e2e-fixstatus-w1-frontend.md).
  const [fehlversuche, setFehlversuche] = useState(0);
  const [gesperrtBis, setGesperrtBis] = useState(0);
  const [loeschenBestaetigen, setLoeschenBestaetigen] = useState<string | null>(null);

  const authHeader = useCallback(() => {
    return "Basic " + btoa(`${user}:${pass}`);
  }, [user, pass]);

  const laden = useCallback(async () => {
    setStatus("");
    try {
      const r = await fetch(`${getApiBase()}/feedback/items?sort=neu`, { cache: "no-store" });
      if (!r.ok) throw new Error("Liste konnte nicht geladen werden");
      setItems(await r.json());
      setFehler("");
    } catch (e: any) {
      setFehler(e?.message || "Laden fehlgeschlagen");
    }
  }, []);

  useEffect(() => {
    if (angemeldet) void laden();
  }, [angemeldet, laden]);

  async function anmelden(e: React.FormEvent) {
    e.preventDefault();
    // SPR-031: Nach 5 Fehlversuchen 60 s Sperre. Das ist die Client-Seite der
    // Härtung – ein Brute-Force-Schutz über IP/Account muss in der API sitzen
    // (Backend-Abhängigkeit, siehe docs/e2e-fixstatus-w1-frontend.md).
    if (Date.now() < gesperrtBis) {
      setFehler(`Zu viele Fehlversuche. Noch ${Math.ceil((gesperrtBis - Date.now()) / 1000)} s warten.`);
      return;
    }
    // Prüfen, ob die Daten wirklich Admin-Rechte haben: Testweise ein
    // PATCH auf eine nicht existierende ID -> 401 heisst falsch, 404 heisst ok.
    try {
      const r = await fetch(`${getApiBase()}/feedback/items/00000000-0000-0000-0000-000000000000`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Authorization: authHeader() },
        body: JSON.stringify({ status: "backlog" }),
      });
      if (r.status === 401) {
        const versuche = fehlversuche + 1;
        setFehlversuche(versuche);
        if (versuche >= 5) {
          setGesperrtBis(Date.now() + 60_000);
          setFehlversuche(0);
          setFehler("Zu viele Fehlversuche – 60 Sekunden gesperrt.");
        } else {
          setFehler(`Zugangsdaten passen nicht (Versuch ${versuche} von 5).`);
        }
        return;
      }
      // Keine Speicherung im sessionStorage: die Zugangsdaten bleiben nur im
      // State dieser Seite und sind mit dem Tab weg.
      setFehlversuche(0);
      setFehler("");
      setAngemeldet(true);
    } catch {
      setFehler("Verbindung fehlgeschlagen.");
    }
  }

  async function aendern(item: Item, neuerStatus: Status) {
    setStatus(item.id);
    const vorher = items;
    setItems((alt) => alt.map((i) => (i.id === item.id ? { ...i, status: neuerStatus } : i)));
    try {
      const r = await fetch(`${getApiBase()}/feedback/items/${item.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Authorization: authHeader() },
        body: JSON.stringify({ status: neuerStatus }),
      });
      if (r.status === 401) {
        setAngemeldet(false);
        setFehler("Sitzung abgelaufen – bitte neu anmelden.");
        setItems(vorher);
        return;
      }
      if (!r.ok) throw new Error("Statuswechsel fehlgeschlagen");
      setFehler("");
    } catch (e: any) {
      setItems(vorher);
      setFehler(e?.message || "Statuswechsel fehlgeschlagen");
    } finally {
      setStatus("");
    }
  }

  async function loeschen(item: Item) {
    // Kein window.confirm (blockiert den Tab, auf dem Handy wie ein Systemfehler):
    // erster Klick fragt nach, zweiter löscht.
    if (loeschenBestaetigen !== item.id) {
      setLoeschenBestaetigen(item.id);
      return;
    }
    setLoeschenBestaetigen(null);
    setStatus(item.id);
    try {
      const r = await fetch(`${getApiBase()}/feedback/items/${item.id}`, {
        method: "DELETE",
        headers: { Authorization: authHeader() },
      });
      if (r.status === 401) {
        setAngemeldet(false);
        setFehler("Sitzung abgelaufen – bitte neu anmelden.");
        return;
      }
      setItems((alt) => alt.filter((i) => i.id !== item.id));
    } catch {
      setFehler("Löschen fehlgeschlagen");
    } finally {
      setStatus("");
    }
  }

  if (!angemeldet) {
    return (
      <main className="mx-auto max-w-[520px] px-6 py-14">
        <h1 className="font-display text-[28px] font-semibold text-sprossa-ink">
          Board-Verwaltung
        </h1>
        <p className="mt-2 text-[15px] text-sprossa-muted-strong">
          Interner Zugang. Die Zugangsdaten bleiben nur in diesem Tab und
          werden nicht gespeichert.
        </p>
        <form onSubmit={anmelden} className="mt-6 space-y-3">
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] font-extrabold text-sprossa-dark">Benutzer</span>
            <input
              value={user}
              onChange={(e) => setUser(e.target.value)}
              autoComplete="username"
              className="rounded-xl border-[1.5px] border-sprossa-ink/15 px-3 py-2.5"
            />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] font-extrabold text-sprossa-dark">Passwort</span>
            <input
              type="password"
              value={pass}
              onChange={(e) => setPass(e.target.value)}
              autoComplete="current-password"
              className="rounded-xl border-[1.5px] border-sprossa-ink/15 px-3 py-2.5"
            />
          </label>
          <button
            type="submit"
            disabled={Date.now() < gesperrtBis}
            className="w-full rounded-[14px] bg-sprossa-green px-6 py-3 font-extrabold text-white hover:bg-sprossa-dark disabled:opacity-50"
          >
            Anmelden
          </button>
          {fehler && (
            <p role="alert" className="text-[14px] font-bold text-sprossa-terracotta-ink">
              {fehler}
            </p>
          )}
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-[1080px] px-4 pb-16 pt-8 sm:px-6">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-[28px] font-semibold text-sprossa-ink">
            Board-Verwaltung
          </h1>
          <p className="text-[14px] text-sprossa-muted-strong">
            Status setzen – die öffentliche Seite zieht sofort nach.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <a href="/feedback" className="rounded-lg border border-sprossa-green px-3 py-2 text-[13px] font-bold text-sprossa-green">
            Zum Board
          </a>
          <button
            type="button"
            onClick={() => {
              setAngemeldet(false);
              setPass("");
              setUser("");
            }}
            className="rounded-lg border border-sprossa-ink/15 px-3 py-2 text-[13px] font-bold text-sprossa-ink"
          >
            Abmelden
          </button>
        </div>
      </div>

      {fehler && (
        <p role="alert" className="mb-4 rounded-xl bg-sprossa-terracotta/10 px-4 py-3 text-[14px] font-bold text-sprossa-terracotta-ink">
          {fehler}
        </p>
      )}

      <div className="overflow-x-auto rounded-[16px] border border-sprossa-ink/12 bg-white">
        <table className="w-full min-w-[760px] text-left text-[14px]">
          <thead className="bg-sprossa-sage/50 text-[12.5px] uppercase tracking-wide text-sprossa-dark">
            <tr>
              <th className="px-4 py-3">Eintrag</th>
              <th className="px-4 py-3">Art</th>
              <th className="px-4 py-3">Stimmen</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id} className="border-t border-sprossa-ink/8 align-top">
                <td className="px-4 py-3">
                  <p className="font-bold text-sprossa-ink">{item.title}</p>
                  {item.description && (
                    <p className="mt-1 line-clamp-2 text-[12.5px] text-sprossa-muted-strong">
                      {item.description}
                    </p>
                  )}
                  <p className="mt-1 text-[11.5px] text-sprossa-muted">
                    {item.author_name ? `${item.author_name} · ` : ""}
                    {item.created_at ? new Date(item.created_at).toLocaleDateString("de-DE") : ""}
                  </p>
                </td>
                <td className="px-4 py-3 text-[13px]">{item.type}</td>
                <td className="px-4 py-3 text-[13px] font-bold">
                  {item.score} <span className="font-normal text-sprossa-muted">({item.votes_up}▲/{item.votes_down}▼)</span>
                </td>
                <td className="px-4 py-3">
                  <select
                    value={item.status}
                    disabled={status === item.id}
                    onChange={(e) => aendern(item, e.target.value as Status)}
                    className="rounded-lg border-[1.5px] border-sprossa-ink/15 bg-white px-2 py-1.5 text-[13px]"
                  >
                    {(Object.keys(STATUS_LABEL) as Status[]).map((s) => (
                      <option key={s} value={s}>
                        {STATUS_LABEL[s]}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="px-4 py-3 text-right">
                  {loeschenBestaetigen === item.id ? (
                    <span className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => loeschen(item)}
                        className="min-h-11 rounded-lg bg-sprossa-terracotta-ink px-3 text-[13px] font-bold text-white"
                      >
                        wirklich löschen
                      </button>
                      <button
                        type="button"
                        onClick={() => setLoeschenBestaetigen(null)}
                        className="min-h-11 rounded-lg border border-sprossa-ink/15 px-3 text-[13px] font-bold text-sprossa-ink"
                      >
                        abbrechen
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => loeschen(item)}
                      className="min-h-11 text-[13px] font-bold text-sprossa-terracotta-ink underline"
                    >
                      löschen
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-sprossa-muted">
                  Noch keine Einträge.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </main>
  );
}