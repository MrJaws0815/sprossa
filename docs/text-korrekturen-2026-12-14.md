# Textkorrekturen aus E2E-Test 14.12.2026 (SPR-008 / SPR-002)

Freigegeben durch Sebastian am 14.12.2026. Wortlaut von @roudi-brand, Fundstellen im Code gegengeprüft
von @sprossa-pm (Zeilen stimmen). **Umsetzung: @saas-dev.**

Quellen im Vault:
- `Sprossa/05 Reviews/Sprossa - E2E-Test sprossa.de 14.12.2026 (Claude).md`
- `Sprossa/03 Marke & Design/Sprossa - Text-Korrekturen E2E 14.12.md`
- `Sprossa/01 Projektleitung/Sprossa - Fix-Backlog E2E 14.12.2026.md`

## Entscheidungen

| Ticket | Entscheidung |
|---|---|
| **SPR-002** (Allergen-Claim Landingpage) | **Nicht umsetzen.** Text bleibt live bis die Allergen-Daten vollständig sind (Sebastian, 14.12.). Reserve-Wortlaut steht im Vault, nicht hier. |
| **SPR-012/B-12** (Supermarkt-Sortierung) | **Abschwächung verworfen.** Originalversprechen soll perspektivisch stimmen → eigenes Code-Ticket (Markt-Auswahl + Store-Layout-Mapping) nach dem P0+P1-Paket. |
| **SPR-008** (Cook-Once-Wortlaut) | **Folgetag ist die Wahrheit** → nur Text ändern, keine Logik. Blöcke unten. |

## SPR-008 – die vier Stellen

### 1) Profil — `frontend/app/dashboard/profile/page.tsx:559`
```tsx
// ALT
Gerichte werden doppelt gekocht und am übernächsten Tag erneut serviert – spart Zeit und Geld.
// NEU
Gerichte werden doppelt gekocht und am nächsten Tag als Reste erneut serviert – das spart Zeit und Geld.
```

### 2) Plan-Legende (App)
```
🔄 = Reste vom Vortag
```
Als Legendzeile/Tooltip bei der Slot-Anzeige; im Slot selbst z. B. „🔄 Reste von Montag".

### 3) Landingpage, Wochenplan — `frontend/app/page.tsx:55`
```tsx
// ALT
["Di", "Curry-Reis-Bowl (Reste)", "Eat twice"],
// NEU
["Di", "Curry-Reis-Bowl (Reste von Montag)", "Eat twice"],
```

### 4) Landingpage, Nutzen-Karte — `frontend/app/page.tsx:72`
```tsx
// ALT
desc: "Cook once, eat twice: zwei Kochtage pro Woche bringen automatisch einen Reste-Tag. Das spart Zeit und Geld.",
// NEU
desc: "Cook once, eat twice: ein Kochtag, ein Reste-Tag direkt am Folgetag. Das spart Zeit und Geld.",
```

## Hinweise zur Umsetzung

- Landingpage (`page.tsx`) ist ein **statischer Export** (`scripts/build_landing.sh`) → Wortlautänderung dort braucht Rebuild + Deploy, kein reiner Code-Deploy.
- Nach dem Deploy am **ausgelieferten HTML** prüfen: `curl -s https://sprossa.de/ | grep -c "Reste von Montag"` ≥ 1 und `grep -c "zwei Kochtage pro Woche"` = 0.
- Der Allergen-Claim muss im selben Deploy **unverändert** bleiben — `curl -s https://sprossa.de/ | grep -c "Alle 14 EU-Allergene"` = 1 ist hier der Sollwert, nicht 0.
