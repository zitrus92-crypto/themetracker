// Screener "AS Rating" (In Play): Filtergruppen im Deepvue-Stil.
// AS = Absolute Strength: Perzentil (1–100) der reinen Kursperformance im
// Zeitraum gegen alle Aktien des Universums, 100 = beste Performance.
// Innerhalb einer Gruppe ALL (Und) oder ANY (Oder), zwischen Gruppen Und.
// Reine Datenfunktionen ohne DOM. Daten: data/screener.json (screener_data.py).

const isNum = (x) => typeof x === "number" && Number.isFinite(x);

/** Feldkatalog: key -> Anzeige + Eingabe-Skalierung (Wert im UI × scale = Rohwert). */
export const FIELDS = {
  mcap:  { label: "Market Cap",        unit: "Mrd $", scale: 1e9, kind: "num" },
  dv20:  { label: "Ø $-Vol 20T",       unit: "Mio $", scale: 1e6, kind: "num" },
  dv50:  { label: "Ø $-Vol 50T",       unit: "Mio $", scale: 1e6, kind: "num" },
  px:    { label: "Kurs",              unit: "$",     scale: 1,   kind: "num" },
  d50:   { label: "Kurs vs SMA 50",    unit: "%",     scale: 1,   kind: "num" },
  d200:  { label: "Kurs vs SMA 200",   unit: "%",     scale: 1,   kind: "num" },
  s200:  { label: "Steigung SMA 200",  unit: "%",     scale: 1,   kind: "num" },
  as1w:  { label: "AS 1W",             unit: "",      scale: 1,   kind: "num" },
  as1m:  { label: "AS 1M",             unit: "",      scale: 1,   kind: "num" },
  as3m:  { label: "AS 3M",             unit: "",      scale: 1,   kind: "num" },
  as6m:  { label: "AS 6M",             unit: "",      scale: 1,   kind: "num" },
  as12m: { label: "AS 12M",            unit: "",      scale: 1,   kind: "num" },
  rs:    { label: "RS-Rating",         unit: "",      scale: 1,   kind: "num" },
  p1w:   { label: "Perf. 1W",          unit: "%",     scale: 1,   kind: "num" },
  p1m:   { label: "Perf. 1M",          unit: "%",     scale: 1,   kind: "num" },
  p3m:   { label: "Perf. 3M",          unit: "%",     scale: 1,   kind: "num" },
  p6m:   { label: "Perf. 6M",          unit: "%",     scale: 1,   kind: "num" },
  adr:   { label: "ADR % 20T",         unit: "%",     scale: 1,   kind: "num" },
  atr:   { label: "ATR % 14T",         unit: "%",     scale: 1,   kind: "num" },
  dh:    { label: "Abstand 52W-Hoch",  unit: "%",     scale: 1,   kind: "num" },
  nb:    { label: "Handelstage",       unit: "T",     scale: 1,   kind: "num" },
  // Weinstein (Wochenschlüsse)
  w30:   { label: "Kurs vs SMA 30W",   unit: "%",     scale: 1,   kind: "num" },
  w30s:  { label: "Steigung SMA 30W",  unit: "%",     scale: 1,   kind: "num" },
  w30t:  { label: "Wochen seit Drehung SMA 30W", unit: "W", scale: 1, kind: "num" },
  mrs:   { label: "Mansfield RS",      unit: "",      scale: 1,   kind: "num" },
  stage: { label: "Stage (Weinstein)", unit: "",      scale: 1,   kind: "text" },
  macmp: { label: "MA-Vergleich",      unit: "",      scale: 1,   kind: "cmp" },
  // Tageswerte (letzter Handelstag) + Bull Snort (Oliver Kell)
  chg1d: { label: "% Veränderung heute", unit: "%",   scale: 1,   kind: "num" },
  rv20:  { label: "RV 20T",            unit: "×",     scale: 1,   kind: "num" },
  dvd:   { label: "$-Volumen heute",   unit: "Mio $", scale: 1e6, kind: "num" },
  dcr:   { label: "DCR",               unit: "%",     scale: 1,   kind: "num" },
  bs_last: { label: "Tage seit Bull Snort", unit: "T", scale: 1,  kind: "num" },
  bs_n:  { label: "Bull Snorts (20 T)", unit: "",     scale: 1,   kind: "num" },
  // Kerzen-Trigger (letzter Handelstag, Playbook nach Jack Corsellis)
  ins:   { label: "Inside Day (1 = ja)", unit: "",  scale: 1,   kind: "num" },
  rngadr: { label: "Spanne heute / ADR", unit: "×",  scale: 1,   kind: "num" },
  lsr:   { label: "Unterer Schatten / Körper", unit: "×", scale: 1, kind: "num" },
  gdr:   { label: "Gap Down Reversal (1 = ja)", unit: "", scale: 1, kind: "num" },
  tb:    { label: "Trigger Bar (1 = ja)", unit: "", scale: 1, kind: "num" },
  sdt:   { label: "Shakeout Demand Tail (1 = ja)", unit: "", scale: 1, kind: "num" },
  pin:   { label: "Pinbar (1 = ja)",  unit: "",      scale: 1,   kind: "num" },
  stp:   { label: "Stop-Abstand (Tief)", unit: "%",  scale: 1,   kind: "num" },
  trig:  { label: "Trigger",           unit: "",      scale: 1,   kind: "text" },
  near:  { label: "Nähe zu MA",        unit: "",      scale: 1,   kind: "near" },
  // Heiße Industry (wie In Play Day/Swing/Position): schwächeres Perzentil der beiden Fenster
  hz_day:   { label: "Industry heiß 1T ∩ 1W · Day",      unit: "Pzt", scale: 1, kind: "num", def: 75, gte: true },
  hz_swing: { label: "Industry heiß 1W ∩ 1M · Swing",    unit: "Pzt", scale: 1, kind: "num", def: 75, gte: true },
  hz_pos:   { label: "Industry heiß 1M ∩ 3M · Position", unit: "Pzt", scale: 1, kind: "num", def: 75, gte: true },
  ind:   { label: "Industry",          unit: "",      scale: 1,   kind: "text" },
};

/** Unter so vielen Handelstagen gilt eine Aktie als jung (IPO-Ausnahme greift). */
export const YOUNG_BARS = 252;
const IPO_DEFAULT = new Set(["d200", "s200", "as1w", "as1m", "as3m", "as6m", "as12m"]);

const AS_FROM = { as1w: "p1w", as1m: "p1m", as3m: "p3m", as6m: "p6m", as12m: "p12m" };

/** Operanden des MA-Vergleichs: Datenfeld (MA relativ zum Kurs in %) -> Name. Kurs = 0. */
export const MA_OPTS = [
  ["px", "Kurs"], ["m_e8", "EMA 8"], ["m_e10", "EMA 10"], ["m_e20", "EMA 20"], ["m_e21", "EMA 21"], ["m_e50", "EMA 50"], ["m_e65", "EMA 65"],
  ["m_s10", "SMA 10"], ["m_s20", "SMA 20"], ["m_s50", "SMA 50"], ["m_s150", "SMA 150"], ["m_s200", "SMA 200"],
  ["m_w10", "SMA 10W"], ["m_w30", "SMA 30W"], ["m_w40", "SMA 40W"],
];
const MA_KEYS = new Set(MA_OPTS.map(([k]) => k));
/** Einheit der MA-Nähe: Prozent oder Vielfaches der ADR % (Standard 1× ADR). */
export const NEAR_UNITS = [["adr", "× ADR"], ["pct", "%"]];
const maVal = (row, k) => (k === "px" ? (isNum(row.px) ? 0 : null) : row[k]);

/** Deepvue-Vorlage aus dem Screenshot ("Include Type: Stocks" ist durch das Universum erfüllt). */
export function defaultGroups() {
  const f = (field, op, value, ipo = false) => ({ field, op, value, on: true, ipo });
  // IPO-Ausnahme dort, wo junge Aktien prinzipiell keinen Wert haben (SMA 200, AS).
  return [
    { mode: "all", filters: [f("mcap", ">", 1), f("dv20", ">", 50)] },
    { mode: "any", filters: [f("d200", ">", 0, true), f("s200", ">", 0, true)] },
    { mode: "any", filters: [f("as1w", ">", 85, true), f("as1m", ">", 85, true), f("as3m", ">", 85, true), f("as6m", ">", 85, true)] },
    { mode: "any", filters: [f("adr", ">", 6), f("atr", ">", 6)] },
  ];
}

// Leere/ungültige Werte bleiben "" (inaktiv) – nie still zu 0 werden lassen.
const numOrBlank = (v) => {
  if (v === null || v === undefined || String(v).trim() === "") return "";
  const x = Number(String(v).replace(",", "."));
  return Number.isFinite(x) ? x : "";
};

/** Zeitfenster-Paare der Horizont-Felder (wie static/inPlayHorizon.js HORIZONS). */
export const HZ_TFS = { hz_day: ["1D", "1W"], hz_swing: ["1W", "1M"], hz_pos: ["1M", "3M"] };

/** Industries {name: {perfs}} -> {hzKey: Map name -> Perzentil}. Perzentil je Fenster
 *  wie inPlayHorizon.rankAndPct (100·(n − Rang)/n), je Paar das schwächere (Minimum). */
export function industryHeat(industries) {
  const list = Object.entries(industries || {}).map(([name, r]) => ({ name, perfs: r?.perfs || {} }));
  const pctOf = (tf) => {
    const valid = list.filter((g) => isNum(g.perfs[tf]));
    const n = valid.length, out = new Map();
    for (const g of valid) out.set(g.name, (100 * (n - (1 + valid.filter((o) => o.perfs[tf] > g.perfs[tf]).length))) / n);
    return out;
  };
  const cache = {};
  const get = (tf) => (cache[tf] ??= pctOf(tf));
  const res = {};
  for (const [k, [a, b]] of Object.entries(HZ_TFS)) {
    const m = new Map();
    for (const [name, pa] of get(a)) { const pb = get(b).get(name); if (isNum(pb)) m.set(name, Math.round(Math.min(pa, pb) * 10) / 10); }
    res[k] = m;
  }
  return res;
}

/** Horizont-Felder an die Zeilen hängen (Industry ohne Daten -> null). */
export function applyHeat(rows, heat) {
  for (const r of rows) for (const k of Object.keys(HZ_TFS)) r[k] = heat?.[k]?.get(r.ind) ?? null;
  return rows;
}

/** Leader an Key-MA (Jack Corsellis): RS-Leader mit intaktem EMA-Trend, Kurs höchstens 1× ADR um EMA 10/21/50. */
function keyMaGroups() {
  const f = (field, op, value, ipo = false, on = true) => ({ field, op, value, on, ipo });
  const cmp = (a, b) => ({ field: "macmp", a, op: ">", b, value: "", on: true, ipo: false });
  const near = (a) => ({ field: "near", a, unit: "adr", op: "<", value: 1, on: true, ipo: false });
  return [
    { mode: "all", filters: [f("dv20", ">", 50), f("adr", ">", 4.5)] },
    { mode: "any", filters: [f("rs", ">", 85), f("as3m", ">", 90, true)] },
    { mode: "all", filters: [cmp("m_e10", "m_e21"), cmp("m_e21", "m_e50")] },
    { mode: "any", filters: [near("m_e10"), near("m_e21"), near("m_e50")] },
  ];
}

/** Eingebaute Vorlagen (nicht löschbar). */
export const PRESETS = {
  deepvue: { label: "Standard", groups: () => defaultGroups() },
  triggers: {
    label: "Trigger heute: TB · SDT · GDR (Corsellis)",
    // Ausführbar am nächsten Tag: Leader an Key-MA mit Kerzen-Trigger am letzten Handelstag
    // (Buy Stop Limit über dem Hoch der Trigger-Kerze).
    groups: () => {
      const g = keyMaGroups();
      const on = (field) => ({ field, op: ">", value: 0, on: true, ipo: false });
      return [...g, { mode: "any", filters: [on("tb"), on("sdt"), on("gdr")] }];
    },
  },
  pinbar: {
    label: "Leader-Pinbar (Liberty Signal)",
    // liberty-signal.com/leading-stocks-pinbar, RS gelockert auf ≥ 90 (RS ganzzahlig: > 89).
    // Scan: Kurs ≥ 10 $, Ø $-Vol 50T ≥ 20 Mio, Perf. 6M > 50 %, max. 20 % unter 52W-Hoch, über SMA 50/200.
    // Trend: EMA 8 > 20 > 50, Kurs > EMA 20. Pinbar-Feld: gezackte Kerze, Six-bar swipe, Berührung EMA 8,
    // Platz bis Vorhoch ≥ 1R, Stop > 2 %. Nicht abgebildet: SPY > EMA 50, EMA-50-Wolken-Reset.
    groups: () => {
      const f = (field, op, value) => ({ field, op, value, on: true, ipo: false });
      const cmp = (a, b) => ({ field: "macmp", a, op: ">", b, value: "", on: true, ipo: false });
      return [
        { mode: "all", filters: [f("px", ">", 10), f("dv50", ">", 20), f("rs", ">", 89), f("p6m", ">", 50),
          f("dh", ">", -20), f("d50", ">", 0), f("d200", ">", 0)] },
        { mode: "all", filters: [cmp("m_e8", "m_e20"), cmp("m_e20", "m_e50"), cmp("px", "m_e20")] },
        { mode: "all", filters: [f("pin", ">", 0)] },
      ];
    },
  },
  leaders136: {
    label: "1/3/6 M. Leader",
    groups: () => [
      { mode: "all", filters: [
        { field: "adr", op: ">", value: 5, on: true, ipo: false },
        { field: "dv20", op: ">", value: 20, on: true, ipo: false },
      ] },
      { mode: "any", filters: [
        { field: "as1m", op: ">", value: 95, on: true, ipo: true },
        { field: "as3m", op: ">", value: 95, on: true, ipo: true },
        { field: "as6m", op: ">", value: 95, on: true, ipo: true },
      ] },
    ],
  },
  weinstein: {
    label: "Stage 2 früh (Weinstein)",
    // Eigene Auslegung: Kaufzone < 15 % über SMA 30W, SMA 30W steigt merklich (> 0,5 % in 4 Wochen,
    // sonst gilt er als flach = Stage 1/3, wie FLAT_PCT in screener_data.py), frisch gedreht (≤ 13 Wochen), Mansfield RS > 0.
    groups: () => {
      const f = (field, op, value) => ({ field, op, value, on: true, ipo: false });
      return [
        { mode: "all", filters: [f("mcap", ">", 1), f("dv20", ">", 20)] },
        { mode: "all", filters: [f("w30", ">", 0), f("w30", "<", 15), f("w30s", ">", 0.5), f("w30t", "<", 14), f("mrs", ">", 0)] },
      ];
    },
  },
  liquid: {
    label: "Liquid Leaders",
    groups: () => [{ mode: "all", filters: [
      { field: "mcap", op: ">", value: 1, on: true, ipo: false },
      { field: "dv20", op: ">", value: 500, on: true, ipo: false },
      { field: "adr", op: ">", value: 5, on: true, ipo: true },
      { field: "stage", op: "contains", value: "2", on: true, ipo: true },
    ] }],
  },
  kell: {
    label: "Bull Snort (Oliver Kell)",
    // Deepvue-Scan: Last > 5 $, RV 20d > 3, % Change heute > 3 %, $-Volumen heute > 20 Mio, DCR > 50 %
    groups: () => [{ mode: "all", filters: [
      { field: "px", op: ">", value: 5, on: true, ipo: false },
      { field: "rv20", op: ">", value: 3, on: true, ipo: false },
      { field: "chg1d", op: ">", value: 3, on: true, ipo: false },
      { field: "dvd", op: ">", value: 20, on: true, ipo: false },
      { field: "dcr", op: ">", value: 50, on: true, ipo: false },
    ] }],
  },
};

/** Gespeicherten Stand prüfen; Unbekanntes fliegt raus, leer -> Vorlage. */
export function sanitizeGroups(g) {
  if (!Array.isArray(g)) return defaultGroups();
  const out = g.filter((x) => x && Array.isArray(x.filters)).map((x) => ({
    mode: x.mode === "any" ? "any" : "all",
    filters: x.filters.filter((f) => f && FIELDS[f.field]).map((f) => FIELDS[f.field].kind === "near" ? {
      field: f.field,
      a: MA_KEYS.has(f.a) && f.a !== "px" ? f.a : "m_e21",
      unit: f.unit === "pct" ? "pct" : "adr",
      op: "<",
      value: numOrBlank(f.value),
      on: f.on !== false,
      ipo: f.ipo === true,
    } : FIELDS[f.field].kind === "cmp" ? {
      field: f.field,
      a: MA_KEYS.has(f.a) ? f.a : "m_e10",
      op: f.op === "<" ? "<" : ">",
      b: MA_KEYS.has(f.b) ? f.b : "m_e20",
      value: "",
      on: f.on !== false,
      ipo: f.ipo === true,
    } : ({
      field: f.field,
      op: FIELDS[f.field].kind === "text" ? "contains" : f.op === "<" ? "<" : ">",
      value: FIELDS[f.field].kind === "text" ? String(f.value ?? "") : numOrBlank(f.value),
      on: f.on !== false,
      // Ohne Angabe (vor 2026-11-29 gespeichert): Standard je Feld wie in der Vorlage.
      ipo: f.ipo === undefined ? IPO_DEFAULT.has(f.field) : f.ipo === true,
    })),
  }));
  return out.length ? out : defaultGroups();
}

/** Perzentil 1–100 je Wert (Anteil des Universums mit Wert <= x). */
export function percentiles(values) {
  const sorted = values.filter(isNum).sort((a, b) => a - b);
  const n = sorted.length;
  return (x) => {
    if (!isNum(x) || !n) return null;
    let lo = 0, hi = n;
    while (lo < hi) { const m = (lo + hi) >> 1; if (sorted[m] <= x) lo = m + 1; else hi = m; }
    return Math.max(1, Math.round((100 * lo) / n));
  };
}

/** Schwellen der Kerzen-Trigger (Playbook nach Jack Corsellis). */
export const TRIGGER = { TB_RNG_ADR: 0.6, TB_RV: 1, SDT_LSR: 2, SDT_DCR: 60 };

/** Trigger Bar = enger Inside Day mit wenig Volumen: Inside Day, Spanne ≤ 0,6× ADR, RV 20T < 1. */
export function triggerBar(r, c = TRIGGER) {
  if (!isNum(r.ins) || !isNum(r.rngadr) || !isNum(r.rv20)) return null;
  return r.ins === 1 && r.rngadr <= c.TB_RNG_ADR && r.rv20 < c.TB_RV ? 1 : 0;
}

/** Shakeout Demand Tail = Hammer/Dragonfly/Takuri: unterer Schatten ≥ 2× Körper, Schluss im oberen Bereich (DCR ≥ 60 %). */
export function demandTail(r, c = TRIGGER) {
  if (!isNum(r.lsr) || !isNum(r.dcr)) return null;
  return r.lsr >= c.SDT_LSR && r.dcr >= c.SDT_DCR ? 1 : 0;
}

/** Trigger-Arten des letzten Handelstags als Text, z. B. "TB SDT" (keine -> null). */
export function triggerText(r) {
  const t = [["tb", "TB"], ["sdt", "SDT"], ["gdr", "GDR"], ["pin", "PIN"]].filter(([k]) => r[k] === 1).map(([, l]) => l);
  return t.length ? t.join(" ") : null;
}

/** screener.json -> Zeilenobjekte inkl. AS-Perzentile und RS. rsOf(sym) optional. */
export function buildRows(data, rsOf = () => null) {
  const fields = data?.fields || [];
  const rows = Object.entries(data?.rows || {}).map(([sym, arr]) => {
    const r = { sym };
    fields.forEach((f, i) => { r[f] = arr[i] ?? null; });
    return r;
  });
  for (const [as, p] of Object.entries(AS_FROM)) {
    const pct = percentiles(rows.map((r) => r[p]));
    for (const r of rows) r[as] = pct(r[p]);
  }
  for (const r of rows) {
    r.rs = rsOf(r.sym) ?? null;
    r.tb = triggerBar(r);
    r.sdt = demandTail(r);
    r.trig = triggerText(r);
  }
  return rows;
}

function passes(row, f) {
  const def = FIELDS[f.field];
  if (def.kind === "cmp") {
    const a = maVal(row, f.a), b = maVal(row, f.b);
    if (!isNum(a) || !isNum(b)) return !!f.ipo && isNum(row.nb) && row.nb < YOUNG_BARS;
    return f.op === "<" ? a < b : a > b;
  }
  if (def.kind === "near") {
    const m = row[f.a], adr = row.adr;
    const lim = f.unit === "pct" ? Number(f.value) : isNum(adr) ? Number(f.value) * adr : null;
    if (!isNum(m) || !isNum(lim)) return !!f.ipo && isNum(row.nb) && row.nb < YOUNG_BARS;
    return Math.abs(m) <= lim;
  }
  const v = row[f.field];
  if (def.kind === "text") {
    if (v == null) return !!f.ipo && isNum(row.nb) && row.nb < YOUNG_BARS;
    return String(v).toLowerCase().includes(String(f.value).toLowerCase());
  }
  if (!isNum(v)) return !!f.ipo && isNum(row.nb) && row.nb < YOUNG_BARS;
  const t = Number(f.value) * def.scale;
  // gte-Felder (Industry heiß) wie In Play: Schwellenwert selbst besteht (≥ bzw. ≤).
  if (def.gte) return f.op === "<" ? v <= t : v >= t;
  return f.op === "<" ? v < t : v > t;
}

const active = (f) => f.on && FIELDS[f.field]
  && (FIELDS[f.field].kind === "cmp" ? MA_KEYS.has(f.a) && MA_KEYS.has(f.b)
    : FIELDS[f.field].kind === "near" ? MA_KEYS.has(f.a) && isNum(Number(f.value)) && String(f.value).trim() !== ""
    : FIELDS[f.field].kind === "text" ? String(f.value ?? "").trim() !== "" : isNum(Number(f.value)) && String(f.value).trim() !== "");

/** Zeilen, die alle Gruppen bestehen (Gruppe ohne aktive Filter = bestanden). */
export function applyGroups(rows, groups) {
  const gs = groups.map((g) => ({ mode: g.mode, fs: g.filters.filter(active) })).filter((g) => g.fs.length);
  return rows.filter((r) => gs.every((g) =>
    g.mode === "any" ? g.fs.some((f) => passes(r, f)) : g.fs.every((f) => passes(r, f))));
}

/** Sortierung; fehlende Werte immer ans Ende. tie = Folgeschlüssel [[key, dir], …]
 *  für Gleichstände (z. B. AS 1M, dann AS 3M); zuletzt Ticker alphabetisch. */
export function sortRows(rows, key, dir = "desc", tie = []) {
  const cmp = (a, b, k, d) => {
    const x = a[k], y = b[k];
    const nx = x == null, ny = y == null;
    if (nx || ny) return nx - ny;
    const s = d === "asc" ? 1 : -1;
    return typeof x === "string" ? s * x.localeCompare(y) : s * (x - y);
  };
  const keys = [[key, dir], ...tie.filter(([k]) => k !== key)];
  return [...rows].sort((a, b) => {
    for (const [k, d] of keys) { const c = cmp(a, b, k, d); if (c) return c; }
    return a.sym.localeCompare(b.sym);
  });
}

// ── Mehrfach-Sortierung ────────────────────────────────────────────────────
export const DEFAULT_SORT = [{ key: "as1m", dir: "desc" }, { key: "as3m", dir: "desc" }];
const SORT_MAX = 4;
const SORTABLE = (k) => k === "sym" || !!FIELDS[k];
const defaultDir = (k) => (k === "sym" || FIELDS[k]?.kind === "text" ? "asc" : "desc");
const flip = (d) => (d === "asc" ? "desc" : "asc");

/** Klick (shift=false): Spalte allein, bzw. Richtung drehen, wenn sie schon
 *  erste Stufe ist. Shift-Klick: Spalte als weitere Stufe anhängen bzw. die
 *  Richtung einer vorhandenen Stufe drehen (max. 4 Stufen). */
export function nextSort(cur, key, shift) {
  const list = Array.isArray(cur) && cur.length ? cur : DEFAULT_SORT;
  const i = list.findIndex((s) => s.key === key);
  if (!shift) return [{ key, dir: i === 0 ? flip(list[0].dir) : defaultDir(key) }];
  if (i >= 0) return list.map((s, j) => (j === i ? { key, dir: flip(s.dir) } : s));
  return list.length >= SORT_MAX ? list : [...list, { key, dir: defaultDir(key) }];
}

/** Gespeicherte Sortierung prüfen (auch altes {key, dir}-Format). */
export function sanitizeSort(v) {
  const arr = Array.isArray(v) ? v : v && typeof v === "object" ? [v] : [];
  const out = arr.filter((s) => s && SORTABLE(s.key)).slice(0, SORT_MAX)
    .map((s) => ({ key: s.key, dir: s.dir === "asc" ? "asc" : "desc" }));
  return out.length ? out : DEFAULT_SORT.map((s) => ({ ...s }));
}

/** TradingView-Import: eine Sektion, Ticker in Listenreihenfolge. */
export function tvText(rows, tvOf = (s) => s.replace(/-/g, "."), title = "AS Rating") {
  if (!rows.length) return "";
  return [`###${title}`, ...rows.map((r) => tvOf(r.sym))].join("\n") + "\n";
}
