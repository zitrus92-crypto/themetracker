import { test } from "node:test";
import assert from "node:assert/strict";
import {
  FIELDS, defaultGroups, sanitizeGroups, percentiles, buildRows, applyGroups, sortRows, tvText,
  DEFAULT_SORT, nextSort, sanitizeSort,
} from "./screener.js";

const data = {
  fields: ["px", "p1w", "p1m", "p3m", "p6m", "p12m", "dv20", "dv50", "d50", "d200", "s200", "adr", "atr", "dh", "mcap", "ind"],
  rows: {
    A: [10, 10, 10, 10, 10, 10, 60e6, 60e6, 5, 5, 1, 7, 7, -1, 2e9, "Gold"],
    B: [10, 5, 5, 5, 5, 5, 60e6, 60e6, 5, -5, -1, 3, 3, -9, 2e9, "Software - Infrastructure"],
    C: [10, 1, 1, 1, 1, 1, 40e6, 40e6, 5, 5, 1, 8, 8, -2, 0.5e9, "Gold"],
    D: [10, null, null, null, null, null, 60e6, 60e6, null, null, null, 7, 7, null, null, "Gold"],
  },
};

test("percentiles: 1–100, beste = 100, null bleibt null", () => {
  const p = percentiles([1, 2, 3, 4]);
  assert.equal(p(4), 100);
  assert.equal(p(1), 25);
  assert.equal(p(null), null);
  assert.equal(percentiles([])(3), null);
});

test("buildRows: AS-Perzentile je Zeitraum und RS", () => {
  const rows = buildRows(data, (s) => (s === "A" ? 92 : null));
  const by = Object.fromEntries(rows.map((r) => [r.sym, r]));
  assert.equal(by.A.as1w, 100);
  assert.equal(by.C.as1w, 33);
  assert.equal(by.D.as1w, null);
  assert.equal(by.A.rs, 92);
  assert.equal(by.B.ind, "Software - Infrastructure");
});

test("applyGroups: Deepvue-Vorlage (ALL/ANY, Gruppen mit Und verknüpft)", () => {
  const rows = buildRows(data);
  const out = applyGroups(rows, defaultGroups()).map((r) => r.sym);
  // A: mcap 2 Mrd, $-Vol 60M, über SMA200, AS 100, ADR 7 -> ja
  // B: unter SMA200 und fallend -> Gruppe 2 scheitert
  // C: $-Vol 40M -> Gruppe 1 scheitert; D: keine Market Cap -> scheitert
  assert.deepEqual(out, ["A"]);
});

test("applyGroups: abgehakte Filter und leere Gruppen zählen nicht; ANY vs ALL", () => {
  const rows = buildRows(data);
  const g = [{ mode: "all", filters: [{ field: "mcap", op: ">", value: 1, on: false }, { field: "adr", op: ">", value: 6, on: true }] },
    { mode: "any", filters: [] }];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["A", "C", "D"]);
  const anyG = [{ mode: "any", filters: [{ field: "adr", op: ">", value: 7.5, on: true }, { field: "p1w", op: "<", value: 6, on: true }] }];
  assert.deepEqual(applyGroups(rows, anyG).map((r) => r.sym), ["B", "C"]);
  const allG = [{ mode: "all", filters: anyG[0].filters }];
  assert.deepEqual(applyGroups(rows, allG).map((r) => r.sym), ["C"]);
});

test("applyGroups: Textfilter Industry und leerer Wert", () => {
  const rows = buildRows(data);
  const g = [{ mode: "all", filters: [{ field: "ind", op: "contains", value: "gold", on: true }] }];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["A", "C", "D"]);
  const empty = [{ mode: "all", filters: [{ field: "adr", op: ">", value: "", on: true }] }];
  assert.equal(applyGroups(rows, empty).length, 4);
});

test("sanitizeGroups: Müll raus, leer -> Vorlage", () => {
  assert.deepEqual(sanitizeGroups(null), defaultGroups());
  const g = sanitizeGroups([{ mode: "x", filters: [{ field: "nope" }, { field: "adr", op: "<", value: "5" }] }]);
  assert.deepEqual(g, [{ mode: "all", filters: [{ field: "adr", op: "<", value: 5, on: true, ipo: false }] }]);
});

test("sortRows: absteigend, fehlende Werte ans Ende; Text", () => {
  const rows = buildRows(data);
  assert.deepEqual(sortRows(rows, "as1w").map((r) => r.sym), ["A", "B", "C", "D"]);
  assert.deepEqual(sortRows(rows, "as1w", "asc").map((r) => r.sym), ["C", "B", "A", "D"]);
  assert.equal(sortRows(rows, "ind", "asc")[0].ind, "Gold");
});

test("tvText", () => {
  assert.equal(tvText([{ sym: "BRK-B" }, { sym: "A" }], (s) => (s === "A" ? "NYSE:A" : s.replace(/-/g, "."))),
    "###AS Rating\nBRK.B\nNYSE:A\n");
  assert.equal(tvText([]), "");
  assert.ok(FIELDS.as3m && FIELDS.mcap.scale === 1e9);
});

test("sanitizeGroups: leerer/ungültiger Wert bleibt leer (kein stiller > 0-Filter)", () => {
  const g = sanitizeGroups([{ mode: "all", filters: [
    { field: "p1w", op: ">", value: "" }, { field: "p1w", op: ">", value: null }, { field: "adr", op: ">", value: "abc" }] }]);
  assert.deepEqual(g[0].filters.map((f) => f.value), ["", "", ""]);
  const rows = buildRows(data);
  assert.equal(applyGroups(rows, g).length, 4);
});

test("sortRows: zweistufig – bei Gleichstand entscheidet der Folgeschlüssel", () => {
  const rows = [
    { sym: "A", as1m: 90, as3m: 70 }, { sym: "B", as1m: 90, as3m: 95 },
    { sym: "C", as1m: 99, as3m: 10 }, { sym: "D", as1m: null, as3m: 99 },
  ];
  assert.deepEqual(sortRows(rows, "as1m", "desc", [["as3m", "desc"]]).map((r) => r.sym), ["C", "B", "A", "D"]);
  assert.deepEqual(sortRows(rows, "as1m", "asc", [["as3m", "desc"]]).map((r) => r.sym), ["B", "A", "C", "D"]);
});


test("nextSort: Klick setzt/dreht, Shift-Klick hängt an/dreht Stufe", () => {
  const d = DEFAULT_SORT;
  assert.deepEqual(d, [{ key: "as1m", dir: "desc" }, { key: "as3m", dir: "desc" }]);
  // Klick auf neue Spalte: nur diese, Text aufsteigend, Zahl absteigend
  assert.deepEqual(nextSort(d, "rs", false), [{ key: "rs", dir: "desc" }]);
  assert.deepEqual(nextSort(d, "ind", false), [{ key: "ind", dir: "asc" }]);
  // Klick auf die einzige Spalte: Richtung drehen
  assert.deepEqual(nextSort([{ key: "rs", dir: "desc" }], "rs", false), [{ key: "rs", dir: "asc" }]);
  // Klick auf erste Stufe einer Mehrfach-Sortierung: auf diese reduzieren, Richtung drehen
  assert.deepEqual(nextSort(d, "as1m", false), [{ key: "as1m", dir: "asc" }]);
  // Shift: anhängen
  assert.deepEqual(nextSort(d, "rs", true), [...d, { key: "rs", dir: "desc" }]);
  // Shift auf vorhandene Stufe: nur deren Richtung drehen
  assert.deepEqual(nextSort(d, "as3m", true), [d[0], { key: "as3m", dir: "asc" }]);
  // höchstens 4 Stufen
  const four = nextSort(nextSort(d, "rs", true), "adr", true);
  assert.equal(nextSort(four, "atr", true).length, 4);
});

test("sanitizeSort: Müll -> Standard, altes Einzelformat wird übernommen", () => {
  assert.deepEqual(sanitizeSort(null), DEFAULT_SORT);
  assert.deepEqual(sanitizeSort([{ key: "nope", dir: "x" }]), DEFAULT_SORT);
  assert.deepEqual(sanitizeSort({ key: "rs", dir: "asc" }), [{ key: "rs", dir: "asc" }]);
  assert.deepEqual(sanitizeSort([{ key: "sym", dir: "asc" }, { key: "rs", dir: "zz" }]),
    [{ key: "sym", dir: "asc" }, { key: "rs", dir: "desc" }]);
});

test("IPO-Ausnahme: junge Aktie ohne Wert besteht den Filter, alte mit Lücke nicht", () => {
  const rows = [
    { sym: "YOUNG", d200: null, nb: 6 },
    { sym: "OLDGAP", d200: null, nb: 400 },
    { sym: "UP", d200: 5, nb: 400 },
    { sym: "DOWN", d200: -5, nb: 400 },
  ];
  const f = (ipo) => [{ mode: "all", filters: [{ field: "d200", op: ">", value: 0, on: true, ipo }] }];
  assert.deepEqual(applyGroups(rows, f(false)).map((r) => r.sym), ["UP"]);
  assert.deepEqual(applyGroups(rows, f(true)).map((r) => r.sym), ["YOUNG", "UP"]);
  // Ausnahme bleibt bei sanitize erhalten, Vorlage hat sie in Gruppe 2 und 3
  assert.equal(sanitizeGroups(f(true))[0].filters[0].ipo, true);
  // alte gespeicherte Filter ohne ipo-Angabe: Standard je Feld (SMA 200/Steigung/AS an, sonst aus)
  assert.equal(sanitizeGroups([{ mode: "all", filters: [{ field: "d200", op: ">", value: 0 }] }])[0].filters[0].ipo, true);
  assert.equal(sanitizeGroups([{ mode: "all", filters: [{ field: "mcap", op: ">", value: 1 }] }])[0].filters[0].ipo, false);
  assert.equal(sanitizeGroups([{ mode: "all", filters: [{ field: "d200", op: ">", value: 0, ipo: false }] }])[0].filters[0].ipo, false);
  const g = defaultGroups();
  assert.ok(g[1].filters.every((x) => x.ipo) && g[2].filters.every((x) => x.ipo));
  assert.ok(g[0].filters.every((x) => !x.ipo) && g[3].filters.every((x) => !x.ipo));
  assert.equal(FIELDS.nb.label, "Handelstage");
});
