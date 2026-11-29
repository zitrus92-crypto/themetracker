# Presets „Liquid Leaders“ + „Bull Snort (Oliver Kell)“ und Bull-Snort-Historie — Plan

**Ziel:** Zwei neue eingebaute Vorlagen im AS-Rating-Screener und eine rückwirkende
Liste aller Bull Snorts der letzten 20 Handelstage.

**Architektur:** Python (`screener_data.py`) rechnet je Aktie die fehlenden
Tageswerte und prüft die Bull-Snort-Regeln für jeden der letzten 20 Handelstage
(Tagesdaten liegen im bestehenden Lauf ohnehin vor — kein neuer Abruf). Der
Browser (`screener.js`) bekommt die Vorlagen und neue Felder; die Historie
erscheint als eigene Ansicht im AS-Rating-Reiter.

## Annahmen (bitte bestätigen oder korrigieren)

1. **Liquid Leaders** = genau die sichtbare Gruppe 1 (AND):
   Market Cap > 1 Mrd · Ø $-Vol 20T > 500 Mio · ADR % 20T > 5 (IPO-Ausnahme an) ·
   Stage enthält „2“ (IPO-Ausnahme an). Weitere Gruppen unterhalb des Screenshots
   habe ich nicht gesehen.
2. **Bull Snort** (Screenshot, Gruppe 1 ALL/AND), Deepvue-Begriffe übersetzt:
   | Deepvue | Bedeutung hier | Schwelle |
   |---|---|---|
   | Last | Schlusskurs des Tages | > 5 $ |
   | RV 20d | Tagesvolumen / Ø Volumen der **20 Vortage** | > 3,0 |
   | % Change – Today | Veränderung zum Vortagesschluss | > 3 % |
   | Dollar Volume | **Tages**-Dollarvolumen (Kurs × Volumen des Tages) | > 20 Mio $ |
   | DCR | Daily Closing Range = (Close − Low) / (High − Low) | > 50 % |
3. **„Letzte 2 Handelswochen“** = die letzten 20 Handelstage inkl. Stichtag (vom Nutzer auf 20 erhöht)
   (SPY-Kalender), dieselben 5 Regeln je Tag, Universum wie Screener
   (Industry-Aktien ohne Shell Companies).

## Tasks

### Task 1: Tageswerte + Bull-Snort-Historie in Python
- `screener_data.metrics` liefert zusätzlich für den letzten Tag:
  `chg1d` (% Veränderung), `rv20` (RV 20d), `dvd` (Tages-$-Volumen), `dcr` (%).
- Neue Funktion `bull_snorts(dates, c, h, l, v, days=20, cfg)` → Liste der Tage
  (ISO-Datum) im Fenster, an denen alle 5 Regeln erfüllt sind, mit den Werten.
  Lücken (None) im Tag oder in den 20 Vortagen → Tag zählt nicht.
- Ergebnis je Aktie: Feld `bs_last` (Handelstage seit letztem Bull Snort, 0 = heute,
  None = keiner in 20 Tagen) und `bs_n` (Anzahl im Fenster) in `screener.json`;
  die Einzelereignisse als eigene kleine Datei `docs/data/bull_snorts.json`
  (`[{t, date, close, chg, rv, dvd, dcr, ind}]`, nach Datum absteigend).
- Schwellen zentral in `SCREEN_CFG["BULL_SNORT"]`; isoliert geschrieben wie die anderen Dateien.
- Tests (TDD): Einzeltag erfüllt/knapp verfehlt je Regel (z. B. RV 2,99 / DCR 49 %),
  Lücke in den Vortagen, Fenster 20 Tage, Ausgabeformat.

### Task 2: Felder + Vorlagen im Screener (JS)
- Neue Felder im Katalog: „% Veränderung heute“, „RV 20T“, „$-Volumen heute“,
  „DCR %“, „Tage seit Bull Snort“, „Bull Snorts (20 T)“.
- Eingebaute Vorlagen: **Standard**, **Stage 2 früh (Weinstein)**,
  **Liquid Leaders**, **Bull Snort (Oliver Kell)** — nicht löschbar.
- Tests (TDD): beide Vorlagen gegen Fixture-Zeilen, Grenzwerte.

### Task 3: Ansicht „Bull Snorts · letzte 2 Wochen“
- Im AS-Rating-Reiter ein Umschalter **„Screener | Bull-Snort-Historie“**.
- Historie: Tabelle Datum · Ticker (RS-Rahmen) · Industry · Close · % Chg · RV · $-Vol ·
  DCR · AS 1M · Stage · heute vs. Snort-Schluss (hält der Snort?), gruppiert nach
  Datum (neueste zuerst); Filter „nur Aktien, die heute über dem Snort-Tief stehen“.
- Liste/Mini-Charts und TradingView-Export (je Datum eine Sektion) wie gewohnt.

### Task 4: Daten erzeugen, prüfen, ausliefern
- Datenlauf, Plausibilität (Stichproben gegen Tageschart, Anzahl je Tag),
  Browser-Check Desktop/Handy, Tests, Push nach `main`, Live-Check.

## Offene Punkte / Grenzen
- Unsere AS/RS sind gegen das eigene Universum gerechnet, Deepvue gegen den
  ganzen US-Markt — für Bull Snort irrelevant (keine Ränge), für Liquid Leaders
  nur über „Stage“ indirekt.
- „Dollar Volume“ könnte bei Deepvue auch der Durchschnitt sein; ich nehme den
  Tageswert, weil der Scan einen einzelnen Ausbruchstag sucht.
