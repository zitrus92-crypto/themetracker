import { test } from "node:test";
import assert from "node:assert/strict";
import {
  FIELDS, defaultGroups, sanitizeGroups, percentiles, buildRows, applyGroups, sortRows, tvText,
  DEFAULT_SORT, nextSort, sanitizeSort, MA_OPTS, PRESETS, industryHeat, applyHeat, triggerBar, demandTail, triggerText,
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


test("MA-Vergleich: EMA 10 > EMA 20, Kurs als Operand, fehlende Werte, IPO-Ausnahme", () => {
  const rows = [
    { sym: "UP", px: 10, m_e10: -1, m_e20: -3, m_s50: -6, nb: 400 },     // EMA10 über EMA20 (näher am Kurs)
    { sym: "DN", px: 10, m_e10: 2, m_e20: 1, m_s50: 4, nb: 400 },        // Kurs unter allen, EMA10 > EMA20? 2 > 1 ja
    { sym: "X", px: 10, m_e10: -2, m_e20: -1, m_s50: 1, nb: 400 },
    { sym: "Y", px: 10, m_e10: null, m_e20: null, nb: 10 },
  ];
  const g = (a, op, b, ipo = false) => [{ mode: "all", filters: [{ field: "macmp", a, op, b, on: true, ipo }] }];
  assert.deepEqual(applyGroups(rows, g("m_e10", ">", "m_e20")).map((r) => r.sym), ["UP", "DN"]);
  assert.deepEqual(applyGroups(rows, g("px", ">", "m_s50")).map((r) => r.sym), ["UP"]);   // Kurs über SMA 50
  assert.deepEqual(applyGroups(rows, g("m_e10", ">", "m_e20", true)).map((r) => r.sym), ["UP", "DN", "Y"]);
  assert.ok(MA_OPTS.some(([k]) => k === "m_w30") && MA_OPTS[0][0] === "px");
  // sanitize behält a/b, ersetzt Unbekanntes durch Standard
  const sg = sanitizeGroups([{ mode: "all", filters: [{ field: "macmp", a: "m_s20", op: "<", b: "zzz" }] }]);
  assert.deepEqual(sg[0].filters[0], { field: "macmp", a: "m_s20", op: "<", b: "m_e20", value: "", on: true, ipo: false });
});

test("Vorlage Stage 2 früh (Weinstein)", () => {
  const w = PRESETS.weinstein.groups();
  const rows = [
    { sym: "EARLY", mcap: 5e9, dv20: 50e6, w30: 8, w30s: 2, w30t: 6, mrs: 5, nb: 400 },
    { sym: "LATE", mcap: 5e9, dv20: 50e6, w30: 30, w30s: 4, w30t: 40, mrs: 20, nb: 400 },
    { sym: "WEAKRS", mcap: 5e9, dv20: 50e6, w30: 5, w30s: 1, w30t: 5, mrs: -3, nb: 400 },
    { sym: "FLAT", mcap: 5e9, dv20: 50e6, w30: 5, w30s: 0.3, w30t: 2, mrs: 5, nb: 400 },   // SMA 30W praktisch flach -> Stage 1/3
    { sym: "IPO", mcap: 5e9, dv20: 50e6, w30: null, w30s: null, w30t: null, mrs: null, nb: 30 },
  ];
  assert.deepEqual(applyGroups(rows, w).map((r) => r.sym), ["EARLY"]);
  assert.equal(PRESETS.deepvue.groups().length, 4);
  assert.ok(FIELDS.w30 && FIELDS.mrs && FIELDS.stage.kind === "text");
});

test("Vorlage Liquid Leaders (Textfilter Stage mit IPO-Ausnahme)", () => {
  const g = PRESETS.liquid.groups();
  const rows = [
    { sym: "LEAD", mcap: 50e9, dv20: 900e6, adr: 6, stage: "2 früh", nb: 400 },
    { sym: "LATE", mcap: 50e9, dv20: 900e6, adr: 6, stage: "2 spät", nb: 400 },
    { sym: "S4", mcap: 50e9, dv20: 900e6, adr: 6, stage: "4", nb: 400 },
    { sym: "ILLIQ", mcap: 50e9, dv20: 400e6, adr: 6, stage: "2 früh", nb: 400 },
    { sym: "IPO", mcap: 50e9, dv20: 900e6, adr: null, stage: null, nb: 30 },
    { sym: "OLDNOSTAGE", mcap: 50e9, dv20: 900e6, adr: 6, stage: null, nb: 400 },
  ];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["LEAD", "LATE", "IPO"]);
  assert.equal(PRESETS.liquid.label, "Liquid Leaders");
});

test("Vorlage Bull Snort (Oliver Kell)", () => {
  const g = PRESETS.kell.groups();
  const ok = { px: 25, rv20: 3.5, chg1d: 5, dvd: 30e6, dcr: 80, nb: 400 };
  const rows = [
    { sym: "OK", ...ok },
    { sym: "RV", ...ok, rv20: 3 },
    { sym: "CHG", ...ok, chg1d: 3 },
    { sym: "DCR", ...ok, dcr: 50 },
    { sym: "PX", ...ok, px: 5 },
    { sym: "DV", ...ok, dvd: 20e6 },
  ];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["OK"]);
  assert.equal(PRESETS.kell.label, "Bull Snort (Oliver Kell)");
  assert.ok(FIELDS.bs_last && FIELDS.bs_n && FIELDS.dvd.scale === 1e6);
  assert.deepEqual(Object.keys(PRESETS), ["deepvue", "triggers", "pinbar", "leaders136", "weinstein", "liquid", "kell"]);
});

test("Key-MA-Gruppen der Trigger-Vorlage: $-Vol, ADR, RS, EMA-Trend, 1× ADR um EMA 10/21/50", () => {
  const g = PRESETS.triggers.groups().slice(0, 4);
  // m_* = (MA / Kurs - 1) * 100; Aufwärtstrend: EMA 10 > 21 > 50
  const ok = { dv20: 60e6, adr: 5, rs: 90, as3m: 50, m_e10: -1, m_e21: -6, m_e50: -12, nb: 400 };
  const rows = [
    { sym: "OK", ...ok },
    { sym: "AS", ...ok, rs: 50, as3m: 95 },
    { sym: "DV", ...ok, dv20: 50e6 },
    { sym: "ADR", ...ok, adr: 4.5 },
    { sym: "RS", ...ok, rs: 80, as3m: 80 },
    { sym: "TREND", ...ok, m_e21: -0.5 },
    { sym: "FAR", ...ok, m_e10: -6, m_e21: -9, m_e50: -15 },
    { sym: "E21", ...ok, m_e10: 6, m_e21: 2, m_e50: -8 },
  ];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["OK", "AS", "E21"]);
  assert.ok(FIELDS.ins && FIELDS.rngadr && FIELDS.lsr && FIELDS.gdr);
  assert.ok(MA_OPTS.some(([k]) => k === "m_e65"));
});

test("Nähe zu MA: Einheit ADR-Vielfaches oder %, Betrag beidseitig, sanitize", () => {
  const row = { sym: "X", adr: 4, m_e21: 3, nb: 400 };
  const grp = (f) => [{ mode: "all", filters: [{ field: "near", a: "m_e21", op: "<", on: true, ipo: false, ...f }] }];
  assert.equal(applyGroups([row], grp({ unit: "adr", value: 1 })).length, 1);      // 3 <= 4
  assert.equal(applyGroups([row], grp({ unit: "adr", value: 0.5 })).length, 0);    // 3 > 2
  assert.equal(applyGroups([{ ...row, m_e21: -3 }], grp({ unit: "pct", value: 3 })).length, 1);
  assert.equal(applyGroups([row], grp({ unit: "pct", value: 2 })).length, 0);
  assert.equal(applyGroups([{ ...row, adr: null }], grp({ unit: "adr", value: 1 })).length, 0);
  const s = sanitizeGroups([{ mode: "all", filters: [{ field: "near", a: "bogus", unit: "x", value: "1,5" }] }]);
  assert.deepEqual(s[0].filters[0], { field: "near", a: "m_e21", unit: "adr", op: "<", value: 1.5, on: true, ipo: false });
});

test("Vorlage 1/3/6 M. Leader: ADR > 5, $-Vol > 20 Mio, AS 1M/3M/6M > 95", () => {
  const g = PRESETS.leaders136.groups();
  const ok = { adr: 6, dv20: 30e6, as1m: 50, as3m: 96, as6m: 50, nb: 400 };
  const rows = [
    { sym: "OK", ...ok }, { sym: "M1", ...ok, as3m: 50, as1m: 99 },
    { sym: "ADR", ...ok, adr: 5 }, { sym: "DV", ...ok, dv20: 20e6 }, { sym: "AS", ...ok, as3m: 95 },
  ];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["OK", "M1"]);
});

test("Industry-Hitze: schwächeres Perzentil beider Fenster, Default 75", () => {
  const ind = {
    A: { perfs: { "1D": 4, "1W": 4, "1M": 1, "3M": 4 } },
    B: { perfs: { "1D": 3, "1W": 3, "1M": 4, "3M": 3 } },
    C: { perfs: { "1D": 2, "1W": 2, "1M": 3, "3M": 2 } },
    D: { perfs: { "1D": 1, "1W": 1, "1M": 2, "3M": null } },
  };
  const h = industryHeat(ind);
  assert.equal(h.hz_day.get("A"), 75);     // Rang 1 von 4 in beiden
  assert.equal(h.hz_swing.get("A"), 0);    // 1M Rang 4 -> 0
  assert.equal(h.hz_pos.get("D"), undefined);
  const rows = applyHeat([{ sym: "X", ind: "A", nb: 400 }, { sym: "Y", ind: "Zzz", nb: 400 }], h);
  assert.equal(rows[0].hz_day, 75);
  assert.equal(rows[1].hz_day, null);
  assert.equal(FIELDS.hz_day.def, 75);
});

test("Industry-heiß-Filter: Schwellenwert selbst besteht (≥ / ≤)", () => {
  const g = (op) => [{ mode: "all", filters: [{ field: "hz_swing", op, value: 75, on: true, ipo: false }] }];
  const rows = [{ sym: "EQ", hz_swing: 75, nb: 400 }, { sym: "LO", hz_swing: 74.9, nb: 400 }];
  assert.deepEqual(applyGroups(rows, g(">")).map((r) => r.sym), ["EQ"]);
  assert.deepEqual(applyGroups(rows, g("<")).map((r) => r.sym), ["EQ", "LO"]);
  // andere Felder bleiben strikt
  assert.equal(applyGroups([{ sym: "A", adr: 5, nb: 400 }], [{ mode: "all", filters: [{ field: "adr", op: ">", value: 5, on: true, ipo: false }] }]).length, 0);
});

test("Vorlage Trigger heute: Key-MA-Leader mit TB, SDT oder GDR", () => {
  const g = PRESETS.triggers.groups();
  const base = { dv20: 60e6, adr: 5, rs: 90, as3m: 50, m_e10: -1, m_e21: -6, m_e50: -12, nb: 400,
    ins: 0, rngadr: 1, rv20: 1.2, lsr: 0.5, dcr: 50, gdr: 0 };
  const mk = (sym, x) => { const r = { sym, ...base, ...x }; return { ...r, tb: triggerBar(r), sdt: demandTail(r) }; };
  const rows = [
    mk("NONE", {}),
    mk("TB", { ins: 1, rngadr: 0.5, rv20: 0.7 }),
    mk("TBVOL", { ins: 1, rngadr: 0.5, rv20: 1.5 }),
    mk("SDT", { lsr: 3, dcr: 85 }),
    mk("SDTLOW", { lsr: 3, dcr: 40 }),
    mk("GDR", { gdr: 1 }),
    mk("GDRFAR", { gdr: 1, m_e10: -8, m_e21: -12, m_e50: -20 }),
  ];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["TB", "SDT", "GDR"]);
  assert.equal(triggerBar({ ins: null, rngadr: 1, rv20: 1 }), null);
});

test("Trigger-Text und Vorlage Leader-Pinbar", () => {
  assert.equal(triggerText({ tb: 1, sdt: 0, gdr: 1, pin: null }), "TB GDR");
  assert.equal(triggerText({ tb: 0, sdt: null }), null);
  const g = PRESETS.pinbar.groups();
  const ok = { px: 50, dv50: 30e6, rs: 90, p6m: 60, dh: -10, d50: 3, d200: 20,
    px_: 0, m_e8: -0.5, m_e20: -2, m_e50: -6, pin: 1, nb: 400 };
  const rows = [
    { sym: "OK", ...ok }, { sym: "RS", ...ok, rs: 89 }, { sym: "PIN", ...ok, pin: 0 },
    { sym: "E20", ...ok, m_e20: 1, m_e8: 2 }, { sym: "HIGH", ...ok, dh: -25 },
  ];
  assert.deepEqual(applyGroups(rows, g).map((r) => r.sym), ["OK"]);
});
