"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { authHeaders, getApiBase } from "../lib/auth";

// Das Board lebt von aktuellen Stimmen: nicht vorrendern und beim Zurück-
// navigieren nicht den Router-Cache zeigen (sonst alter Status nach Wechsel).
export const dynamic = "force-dynamic";

/**
 * Öffentliches Feedback-Board (Kanban).
 *
 * Jeder kann Wünsche, Ideen und Fehler eintragen und mit Up-/Downvotes
 * abstimmen - ohne Konto. Eine Stimme pro Eintrag und Browser/IP, umschaltbar
 * und zurücknehmbar; die Zuordnung passiert serverseitig über einen Hash,
 * hier wird kein Cookie gesetzt.
 *
 * Statusspalten und -wechsel gehören der Redaktion: s. /feedback/board.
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
  released_at: string | null;
  votes_up: number;
  votes_down: number;
  score: number;
  my_vote: number;
};

const SPALTEN: { key: Status; label: string; hinweis: string }[] = [
  { key: "waitlist", label: "Warteliste", hinweis: "neu eingegangen" },
  { key: "backlog", label: "Backlog", hinweis: "angenommen" },
  { key: "design", label: "Design", hinweis: "wird entworfen" },
  { key: "development", label: "Entwicklung", hinweis: "wird gebaut" },
  { key: "test", label: "Test", hinweis: "wird geprüft" },
  { key: "ready", label: "Ready for Deploy", hinweis: "fertig, wartet auf Release" },
  { key: "released", label: "Released", hinweis: "ist live" },
];

const TYPEN = [
  { key: "feature", label: "Feature-Wunsch", farbe: "bg-sprossa-green/12 text-sprossa-dark" },
  { key: "idee", label: "Idee", farbe: "bg-sprossa-sage text-sprossa-dark" },
  { key: "bug", label: "Fehler", farbe: "bg-sprossa-terracotta/15 text-sprossa-terracotta-ink" },
  { key: "lob", label: "Lob", farbe: "bg-sprossa-amber/20 text-sprossa-ink" },
  { key: "sonstiges", label: "Sonstiges", farbe: "bg-sprossa-muted/15 text-sprossa-muted-strong" },
];

function typInfo(key: string) {
  return TYPEN.find((t) => t.key === key) ?? TYPEN[4];
}

export default function FeedbackBoardPage() {
  const [items, setItems] = useState<Item[]>([]);
  const [laden, setLaden] = useState(true);
  const [fehler, setFehler] = useState("");
  const [sort, setSort] = useState<"votes" | "neu">("votes");

  const [titel, setTitel] = useState("");
  const [beschreibung, setBeschreibung] = useState("");
  const [typ, setTyp] = useState("feature");
  const [name, setName] = useState("");
  const [honig, setHonig] = useState(""); // Honeypot
  const [sendet, setSendet] = useState(false);
  const [meldung, setMeldung] = useState<{ ok: boolean; text: string } | null>(null);
  // SPR-031: Der Link zur Board-Verwaltung ist kein öffentliches Angebot.
  // Er erscheint nur, wenn die Sitzung eine Admin-Rolle trägt. Das Feld fehlt
  // der API heute (UserOut ohne role/is_admin) – bis dahin bleibt der Link
  // verborgen; die Route selbst ist noindex und login-geschützt.
  const [istAdmin, setIstAdmin] = useState(false);

  useEffect(() => {
    let ab = false;
    fetch(`${getApiBase()}/auth/me`, { headers: authHeaders(), cache: "no-store", credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (ab || !d) return;
        setIstAdmin(d?.is_admin === true || d?.role === "admin");
      })
      .catch(() => {});
    return () => {
      ab = true;
    };
  }, []);

  const laden_ = useCallback(async () => {
    try {
      const r = await fetch(`${getApiBase()}/feedback/items?sort=${sort}&t=${Date.now()}`, {
        cache: "no-store",
      });
      if (!r.ok) throw new Error("Liste konnte nicht geladen werden");
      setItems(await r.json());
      setFehler("");
    } catch (e: any) {
      setFehler(e?.message || "Board konnte nicht geladen werden");
    } finally {
      setLaden(false);
    }
  }, [sort]);

  useEffect(() => {
    void laden_();
  }, [laden_]);

  const nachSpalte = useMemo(() => {
    const map = new Map<Status, Item[]>();
    for (const s of SPALTEN) map.set(s.key, []);
    for (const i of items) {
      const liste = map.get(i.status as Status);
      if (liste) liste.push(i);
    }
    return map;
  }, [items]);

  async function abstimmen(item: Item, richtung: 1 | -1) {
    // Optimistisch: sofort umschalten, Server korrigiert danach.
    const vorher = items;
    setItems((alt) =>
      alt.map((i) => (i.id === item.id ? { ...i, my_vote: i.my_vote === richtung ? 0 : richtung } : i)),
    );
    try {
      const r = await fetch(`${getApiBase()}/feedback/items/${item.id}/vote`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ direction: richtung }),
      });
      if (!r.ok) throw new Error("Stimme nicht gespeichert");
      const d = await r.json();
      setItems((alt) =>
        alt.map((i) =>
          i.id === item.id
            ? { ...i, votes_up: d.votes_up, votes_down: d.votes_down, score: d.score, my_vote: d.my_vote }
            : i,
        ),
      );
    } catch {
      setItems(vorher);
      setFehler("Stimme konnte nicht gespeichert werden – bitte nochmal.");
    }
  }

  async function eintragen(e: React.FormEvent) {
    e.preventDefault();
    setMeldung(null);
    if (titel.trim().length < 4) {
      setMeldung({ ok: false, text: "Bitte einen Titel mit mindestens 4 Zeichen angeben." });
      return;
    }
    setSendet(true);
    try {
      const r = await fetch(`${getApiBase()}/feedback/items`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: titel.trim(),
          description: beschreibung.trim() || null,
          type: typ,
          author_name: name.trim() || null,
          website: honig,
        }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        setMeldung({
          ok: false,
          text: typeof d?.detail === "string" ? d.detail : "Eintrag konnte nicht gespeichert werden.",
        });
        return;
      }
      setTitel("");
      setBeschreibung("");
      setName("");
      setMeldung({ ok: true, text: "Danke! Euer Eintrag steht jetzt in der Warteliste." });
      await laden_();
    } catch {
      setMeldung({ ok: false, text: "Eintrag konnte nicht gespeichert werden – bitte nochmal." });
    } finally {
      setSendet(false);
    }
  }

  return (
    <main className="mx-auto max-w-[1280px] px-4 pb-16 pt-8 sm:px-6">
      <header className="mb-6">
        <h1 className="font-display text-[clamp(28px,4vw,40px)] font-semibold leading-tight text-sprossa-ink">
          Was sollen wir als Nächstes bauen?
        </h1>
        <p className="mt-2 max-w-[52em] text-[16px] leading-[1.6] text-sprossa-muted-strong">
          Hier sammeln wir Wünsche, Ideen und Fehler. Stimmt mit ▲/▼ ab – was oben
          steht, bauen wir zuerst. Der Status zeigt, wo ein Eintrag gerade steht.
        </p>
      </header>

      {/* ═══ Eintrag anlegen ═══ */}
      <form
        onSubmit={eintragen}
        className="mb-8 rounded-[18px] border border-sprossa-ink/12 bg-white p-5"
      >
        <h2 className="mb-3 font-display text-xl font-semibold text-sprossa-ink">
          Eigenen Eintrag hinzufügen
        </h2>
        <div className="grid gap-3 sm:grid-cols-[1.4fr_.6fr]">
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] font-extrabold text-sprossa-dark">Titel</span>
            <input
              value={titel}
              onChange={(e) => setTitel(e.target.value)}
              maxLength={160}
              placeholder="z. B. Wochenplan als PDF exportieren"
              className="rounded-xl border-[1.5px] border-sprossa-ink/15 px-3 py-2.5 text-[15px] focus:border-sprossa-green focus:outline-none focus:ring-4 focus:ring-sprossa-green/15"
            />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] font-extrabold text-sprossa-dark">Art</span>
            <select
              value={typ}
              onChange={(e) => setTyp(e.target.value)}
              className="rounded-xl border-[1.5px] border-sprossa-ink/15 bg-white px-3 py-2.5 text-[15px] focus:border-sprossa-green focus:outline-none"
            >
              {TYPEN.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="mt-3 flex flex-col gap-1.5">
          <span className="text-[13px] font-extrabold text-sprossa-dark">
            Beschreibung <span className="font-normal text-sprossa-muted">(optional)</span>
          </span>
          <textarea
            value={beschreibung}
            onChange={(e) => setBeschreibung(e.target.value)}
            rows={3}
            maxLength={4000}
            placeholder="Was genau fehlt euch? Was wäre euch wichtig?"
            className="rounded-xl border-[1.5px] border-sprossa-ink/15 px-3 py-2.5 text-[15px] focus:border-sprossa-green focus:outline-none focus:ring-4 focus:ring-sprossa-green/15"
          />
        </label>
        <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] font-extrabold text-sprossa-dark">
              Name <span className="font-normal text-sprossa-muted">(optional)</span>
            </span>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
              placeholder="Damit wir wissen, von wem die Idee ist"
              className="rounded-xl border-[1.5px] border-sprossa-ink/15 px-3 py-2.5 text-[15px] focus:border-sprossa-green focus:outline-none"
            />
          </label>
          <button
            type="submit"
            disabled={sendet}
            className="rounded-[14px] bg-sprossa-green px-6 py-3 text-[15px] font-extrabold text-white transition hover:bg-sprossa-dark disabled:cursor-progress disabled:bg-[#9db3a1]"
          >
            {sendet ? "Wird gesendet …" : "Eintrag absenden"}
          </button>
        </div>

        {/* Honeypot: für Menschen unsichtbar, Bots füllen es */}
        <input
          tabIndex={-1}
          autoComplete="off"
          value={honig}
          onChange={(e) => setHonig(e.target.value)}
          name="website"
          aria-hidden="true"
          className="pointer-events-none absolute left-[-9999px] h-0 w-0 opacity-0"
        />

        {meldung && (
          <p
            role={meldung.ok ? "status" : "alert"}
            className={`mt-3 text-[14px] font-bold ${
              meldung.ok ? "text-sprossa-dark" : "text-sprossa-terracotta-ink"
            }`}
          >
            {meldung.text}
          </p>
        )}
        <p className="mt-2 text-[12.5px] text-sprossa-muted">
          Ohne Konto möglich. Wir speichern nur einen Hash eurer IP – für Spam-Schutz
          und damit jede Stimme einmal zählt.
        </p>
      </form>

      {/* ═══ Sortierung ═══ */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-extrabold text-sprossa-dark">Sortieren:</span>
        {(
          [
            ["votes", "Beliebteste"],
            ["neu", "Neueste"],
          ] as const
        ).map(([wert, label]) => (
          <button
            key={wert}
            type="button"
            onClick={() => setSort(wert)}
            aria-pressed={sort === wert}
            className={`rounded-lg px-3 py-1.5 text-[13px] font-bold transition ${
              sort === wert
                ? "bg-sprossa-green text-white"
                : "border border-sprossa-ink/15 text-sprossa-ink hover:bg-sprossa-sage"
            }`}
          >
            {label}
          </button>
        ))}
        <span className="ml-auto text-[13px] text-sprossa-muted">
          {items.length} {items.length === 1 ? "Eintrag" : "Einträge"}
        </span>
      </div>

      {fehler && (
        <p role="alert" className="mb-4 rounded-xl bg-sprossa-terracotta/10 px-4 py-3 text-[14px] font-bold text-sprossa-terracotta-ink">
          {fehler}
        </p>
      )}

      {/* ═══ Kanban ═══ */}
      {laden ? (
        <p className="text-sprossa-muted">Board wird geladen …</p>
      ) : (
        <div className="-mx-4 overflow-x-auto px-4 pb-3 sm:mx-0 sm:px-0">
          <div className="flex min-w-[900px] gap-3">
            {SPALTEN.map((spalte) => {
              const liste = nachSpalte.get(spalte.key) ?? [];
              return (
                <section
                  key={spalte.key}
                  className="w-[240px] shrink-0 rounded-[16px] bg-sprossa-sage/35 p-3"
                  aria-label={`Spalte ${spalte.label}`}
                >
                  <div className="mb-2 flex items-baseline justify-between gap-2 px-1">
                    <h2 className="text-[14px] font-extrabold text-sprossa-ink">{spalte.label}</h2>
                    <span className="rounded-full bg-white px-2 py-0.5 text-[12px] font-bold text-sprossa-muted-strong">
                      {liste.length}
                    </span>
                  </div>
                  <p className="mb-2 px-1 text-[11.5px] text-sprossa-muted">{spalte.hinweis}</p>

                  <ul className="space-y-2">
                    {liste.map((item) => {
                      const t = typInfo(item.type);
                      return (
                        <li key={item.id} className="rounded-[12px] border border-sprossa-ink/10 bg-white p-3">
                          <div className="mb-1.5 flex items-start gap-2">
                            <div className="flex flex-col items-center">
                              <button
                                type="button"
                                onClick={() => abstimmen(item, 1)}
                                aria-pressed={item.my_vote === 1}
                                aria-label={`Für "${item.title}" stimmen`}
                                className={`rounded-md px-1.5 py-0.5 text-[13px] font-bold leading-none transition ${
                                  item.my_vote === 1
                                    ? "bg-sprossa-green text-white"
                                    : "text-sprossa-muted hover:bg-sprossa-sage"
                                }`}
                              >
                                ▲
                              </button>
                              <span className="my-0.5 text-[13px] font-extrabold text-sprossa-ink">
                                {item.score}
                              </span>
                              <button
                                type="button"
                                onClick={() => abstimmen(item, -1)}
                                aria-pressed={item.my_vote === -1}
                                aria-label={`Gegen "${item.title}" stimmen`}
                                className={`rounded-md px-1.5 py-0.5 text-[13px] font-bold leading-none transition ${
                                  item.my_vote === -1
                                    ? "bg-sprossa-terracotta-ink text-white"
                                    : "text-sprossa-muted hover:bg-sprossa-terracotta/10"
                                }`}
                              >
                                ▼
                              </button>
                            </div>
                            <div className="min-w-0 flex-1">
                              <p className="text-[14px] font-bold leading-snug text-sprossa-ink">
                                {item.title}
                              </p>
                              <span className={`mt-1 inline-block rounded px-1.5 py-0.5 text-[10.5px] font-extrabold uppercase tracking-wide ${t.farbe}`}>
                                {t.label}
                              </span>
                              {item.description && (
                                <p className="mt-1.5 line-clamp-3 text-[12.5px] leading-snug text-sprossa-muted-strong">
                                  {item.description}
                                </p>
                              )}
                              <p className="mt-1.5 text-[11px] text-sprossa-muted">
                                {item.author_name ? `${item.author_name} · ` : ""}
                                {item.votes_up} ▲ / {item.votes_down} ▼
                              </p>
                            </div>
                          </div>
                        </li>
                      );
                    })}
                    {liste.length === 0 && (
                      <li className="rounded-[12px] border border-dashed border-sprossa-ink/15 px-3 py-4 text-center text-[12px] text-sprossa-muted">
                        noch nichts hier
                      </li>
                    )}
                  </ul>
                </section>
              );
            })}
          </div>
        </div>
      )}

      {istAdmin && (
        <p className="mt-6 text-[13px] text-sprossa-muted">
          Redaktion/Status ändern:{" "}
          <a href="/feedback/board" rel="nofollow" className="font-bold text-sprossa-green underline">
            Board-Verwaltung
          </a>
        </p>
      )}
    </main>
  );
}