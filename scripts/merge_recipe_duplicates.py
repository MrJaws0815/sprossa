"""SPR-020: exakte Titel-Dubletten zusammenführen (Dry-Run / --apply).

Regel: Keeper = die Version mit dem besseren Inhalt (Bild, längere Anleitung,
mehr Zutaten). Deren meal_slots-Referenzen werden auf den Keeper umgehängt,
erst danach wird die schwächere Version gelöscht. FGK-Reihenfolge beachten:
meal_slots zuerst umhängen, dann recipe_ingredients löschen, dann recipe.
"""
import json, re, subprocess, unicodedata, sys

APPLY = "--apply" in sys.argv
DB = ("docker", "exec", "sprossa-test-db", "psql", "-U", "sprossa", "-d", "sprossa_test",
      "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c")


def sql(stmt):
    return subprocess.run(DB + (stmt,), capture_output=True, text=True)


def q(stmt):
    out = sql(stmt)
    if out.returncode != 0:
        raise SystemExit(f"SQL-Fehler: {out.stderr[:300]}")
    return json.loads(out.stdout.strip()) if out.stdout.strip() else []


rows = q("""SELECT json_agg(row_to_json(t)) FROM (
  SELECT r.id, r.title, r.image_url, length(COALESCE(r.instructions,'')) ins_len,
         (SELECT count(*) FROM meal_slots ms WHERE ms.recipe_id=r.id) slots,
         (SELECT count(*) FROM recipe_ingredients ri WHERE ri.recipe_id=r.id) zutaten
  FROM recipes r) t;""")


def norm(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return " ".join(sorted(w for w in t.split() if len(w) > 2))


gruppen = {}
for r in rows:
    gruppen.setdefault(norm(r["title"]), []).append(r)

plan = []
for titel_norm, gruppe in gruppen.items():
    if len(gruppe) < 2:
        continue
    gruppe.sort(key=lambda r: (1 if r["image_url"] else 0, r["ins_len"], r["zutaten"]), reverse=True)
    keeper, weg = gruppe[0], gruppe[1:]
    plan.append((keeper, weg))

print(f"{sum(len(w) for _, w in plan)} Rezepte würden gelöscht, {len(plan)} bleiben als Keeper.\n")
stmt_liste = []
for keeper, weg in plan:
    print(f"KEEP {keeper['title']} (slots={keeper['slots']}, bild={'j' if keeper['image_url'] else 'n'}, ins={keeper['ins_len']})")
    for w in weg:
        refs = w["slots"]
        print(f"  WEG {w['title']} (slots={refs}) → {refs} Slots werden auf den Keeper umgehängt")
        stmt_liste.append(f"UPDATE meal_slots SET recipe_id='{keeper['id']}' WHERE recipe_id='{w['id']}';")
        stmt_liste.append(f"DELETE FROM recipe_ingredients WHERE recipe_id='{w['id']}';")
        stmt_liste.append(f"DELETE FROM recipes WHERE id='{w['id']}';")

if not APPLY:
    print("\nDry-Run — nichts geschrieben. Mit --apply ausführen.")
    sys.exit(0)

print("\n=== APPLY ===")


def scalar(stmt):
    v = q(stmt)
    return int(v) if isinstance(v, int) else int(v[0])


vorher_slots = scalar("SELECT count(*)::int AS n FROM meal_slots;")
vorher_rezepte = scalar("SELECT count(*)::int AS n FROM recipes;")
for stmt in stmt_liste:
    r = sql(stmt)
    if r.returncode != 0:
        print("FEHLER:", stmt, r.stderr[:200])
        sys.exit(1)
nachher_slots = scalar("SELECT count(*)::int AS n FROM meal_slots;")
nachher_rezepte = scalar("SELECT count(*)::int AS n FROM recipes;")
verwaist = scalar("""SELECT count(*)::int AS n FROM meal_slots ms
                LEFT JOIN recipes r ON r.id = ms.recipe_id WHERE r.id IS NULL;""")
print(f"Rezepte {vorher_rezepte} → {nachher_rezepte} (erwartet -{sum(len(w) for _, w in plan)})")
print(f"meal_slots {vorher_slots} → {nachher_slots} (muss gleich bleiben)")
print(f"verwaiste Slots: {verwaist} (muss 0 sein)")
