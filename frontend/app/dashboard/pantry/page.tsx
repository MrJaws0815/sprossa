"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Package, Plus, Trash2 } from "lucide-react";
import { authHeaders, getApiBase } from "../../lib/auth";

/**
 * L-03: Vorratsabgleich ("Was ist noch da?").
 *
 * Wer weiß, dass Mehl und Reis noch im Schrank stehen, kauft sie nicht
 * doppelt. Bewusst eine schlichte Liste: Der Vorrat ist selten vollständig -
 * er soll die Einkaufsliste entlasten, nicht Buchhaltung erzwingen.
 */
export default function PantryPage() {
  const [items, setItems] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [menge, setMenge] = useState("");
  const [laden, setLaden] = useState(true);
  const [fehler, setFehler] = useState("");

  async function laden_() {
    try {
      const r = await fetch(`${getApiBase()}/pantry`, { headers: authHeaders() });
      if (!r.ok) throw new Error();
      setItems(await r.json());
    } catch {
      setFehler("Vorrat konnte nicht geladen werden.");
    } finally {
      setLaden(false);
    }
  }

  useEffect(() => {
    laden_();
  }, []);

  async function hinzufuegen(e: React.FormEvent) {
    e.preventDefault();
    const wert = name.trim();
    if (!wert) return;
    setFehler("");
    try {
      const r = await fetch(`${getApiBase()}/pantry`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ name: wert, quantity: menge || null }),
      });
      if (!r.ok) throw new Error();
      setName("");
      setMenge("");
      await laden_();
    } catch {
      setFehler("Konnte nicht gespeichert werden.");
    }
  }

  async function entfernen(id: string) {
    const vorher = items;
    setItems(items.filter((i) => i.id !== id));
    try {
      const r = await fetch(`${getApiBase()}/pantry/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      if (!r.ok) setItems(vorher);
    } catch {
      setItems(vorher);
    }
  }

  return (
    <section className="py-8">
      <Link href="/dashboard/grocery" className="text-sm text-sprossa-green hover:underline">
        ← Zur Einkaufsliste
      </Link>

      <h1 className="mt-3 mb-2 font-display text-2xl font-bold text-sprossa-ink">
        Was ist noch da?
      </h1>
      <p className="mb-6 text-sm text-sprossa-muted">
        Trage ein, was im Schrank steht. Beim nächsten Einkauf sagen wir dir,
        was du wahrscheinlich nicht kaufen musst.
      </p>

      <form onSubmit={hinzufuegen} className="mb-6 flex flex-wrap gap-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Zutat, z.B. Mehl"
          aria-label="Zutat"
          className="min-h-11 flex-1 rounded-xl border-2 border-sprossa-muted/20 bg-white px-4 text-sprossa-ink"
        />
        <input
          value={menge}
          onChange={(e) => setMenge(e.target.value)}
          placeholder="Menge (optional)"
          aria-label="Menge"
          className="min-h-11 w-36 rounded-xl border-2 border-sprossa-muted/20 bg-white px-4 text-sprossa-ink"
        />
        <button
          type="submit"
          className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-sprossa-green px-4 font-bold text-white hover:bg-sprossa-dark"
        >
          <Plus className="size-4" aria-hidden="true" />
          Hinzufügen
        </button>
      </form>

      {fehler && (
        <p role="alert" className="mb-4 rounded-lg bg-sprossa-error/10 px-4 py-2 text-sm text-sprossa-error">
          {fehler}
        </p>
      )}

      {laden ? (
        <p className="text-sprossa-muted">Vorrat wird geladen …</p>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-sprossa-ink/10 bg-white p-8 text-center">
          <Package className="mx-auto mb-3 size-8 text-sprossa-green" aria-hidden="true" />
          <p className="font-display text-lg font-semibold text-sprossa-ink">
            Noch nichts eingetragen
          </p>
          <p className="mx-auto mt-1 max-w-sm text-sm text-sprossa-muted">
            Auch ein halber Vorrat hilft: Schon drei Zutaten sparen dir beim
            nächsten Einkauf den doppelten Kauf.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-sprossa-ink/10 rounded-xl border border-sprossa-ink/10 bg-white">
          {items.map((i) => (
            <li key={i.id} className="flex min-h-[52px] items-center justify-between gap-3 px-4">
              <span className="text-sprossa-ink">
                <strong>{i.name}</strong>
                {i.quantity ? <span className="text-sprossa-muted"> · {i.quantity} {i.unit || ""}</span> : null}
              </span>
              <button
                onClick={() => entfernen(i.id)}
                aria-label={`${i.name} entfernen`}
                className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl text-sprossa-muted hover:bg-sprossa-error/10 hover:text-sprossa-error"
              >
                <Trash2 className="size-5" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}