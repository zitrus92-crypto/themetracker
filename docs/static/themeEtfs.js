// In-Play-Unterreiter "Themen-ETFs": wie stehen die Themen, welche ETF handeln?
// Daten: data/theme_etfs.json (leaders.py / screener_data.build_etf_out).
// AS = Perzentil (1–100) der Performance im Zeitraum NUR unter den Themen-ETFs.
// Reine Datenfunktionen ohne DOM.

export const TF_KEYS = { "1W": "p1w", "1M": "p1m", "3M": "p3m", "6M": "p6m" };

const isNum = (x) => typeof x === "number" && Number.isFinite(x);
const median = (xs) => {
  const s = xs.filter(isNum).sort((a, b) => a - b);
  if (!s.length) return null;
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

function percentileFn(values) {
  const s = values.filter(isNum).sort((a, b) => a - b);
  return (x) => {
    if (!isNum(x) || !s.length) return null;
    let lo = 0, hi = s.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (s[m] <= x) lo = m + 1; else hi = m; }
    return Math.max(1, Math.round((100 * lo) / s.length));
  };
}

/** Themen (Median der ETFs im Zeitraum, absteigend) mit ihren gefilterten ETFs. */
export function buildEtfView(data, { tf = "1M", minDvolM = 5, prio1 = false, stage2 = false } = {}) {
  const key = TF_KEYS[tf] || "p1m";
  const fields = data?.fields || [];
  const all = Object.entries(data?.rows || {}).map(([sym, arr]) => {
    const r = { sym };
    fields.forEach((f, i) => { r[f] = arr[i] ?? null; });
    return r;
  });
  const pct = percentileFn(all.map((r) => r[key]));
  for (const r of all) { r.perf = r[key]; r.as = pct(r[key]); }
  const kept = all.filter((r) =>
    (minDvolM <= 0 || (isNum(r.dv20) && r.dv20 >= minDvolM * 1e6))
    && (!prio1 || r.prio === 1)
    && (!stage2 || String(r.stage ?? "").startsWith("2")));
  const byTheme = new Map();
  for (const r of kept) {
    if (!byTheme.has(r.theme)) byTheme.set(r.theme, []);
    byTheme.get(r.theme).push(r);
  }
  const themes = [...byTheme].map(([name, etfs]) => ({
    name,
    median: median(etfs.map((e) => e.perf)),
    etfs: etfs.sort((a, b) => (isNum(b.perf) ? b.perf : -Infinity) - (isNum(a.perf) ? a.perf : -Infinity) || a.sym.localeCompare(b.sym)),
  })).sort((a, b) => (isNum(b.median) ? b.median : -Infinity) - (isNum(a.median) ? a.median : -Infinity) || a.name.localeCompare(b.name));
  return { themes, total: all.length, hidden: data?.hidden || [], key };
}

/** TradingView-Import: je Thema eine Sektion, ETFs in Anzeige-Reihenfolge. */
export function etfTvText(themes) {
  const lines = [];
  for (const t of themes) {
    if (!t.etfs.length) continue;
    lines.push(`###${String(t.name).replace(/,/g, " ")}`, ...t.etfs.map((e) => e.sym));
  }
  return lines.length ? lines.join("\n") + "\n" : "";
}

export function etfClipboard(themes) {
  return themes.flatMap((t) => t.etfs.map((e) => e.sym)).join(",");
}
