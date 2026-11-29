import { test } from "node:test";
import assert from "node:assert/strict";
import { TF_KEYS, buildEtfView, etfTvText, etfClipboard } from "./themeEtfs.js";

const data = {
  fields: ["px", "p1w", "p1m", "p3m", "p6m", "dv20", "stage", "name", "theme", "prio"],
  rows: {
    CIBR: [70, 1, 8, 20, 30, 60e6, "2 früh", "First Trust Cyber", "Cybersecurity", 1],
    BUG:  [30, 2, 6, 15, 25, 6e6, "2 spät", "Global X Cyber", "Cybersecurity", 2],
    HACK: [60, 0, 4, 10, 20, 3e6, "2 spät", "ETFMG Cyber", "Cybersecurity", 1],
    URA:  [40, -1, -5, 2, 5, 80e6, "4", "Global X Uranium", "Nuclear", 1],
    NLR:  [90, -2, -3, 1, 4, 10e6, "3", "VanEck Nuclear", "Nuclear", 1],
  },
  hidden: [{ t: "DEAD", theme: "Nuclear", reason: "kein Kurs" }],
};

test("TF_KEYS", () => {
  assert.deepEqual(TF_KEYS, { "1W": "p1w", "1M": "p1m", "3M": "p3m", "6M": "p6m" });
});

test("buildEtfView: Themen nach Median sortiert, ETFs nach Perf, AS unter ETFs", () => {
  const v = buildEtfView(data, { tf: "1M", minDvolM: 5 });
  assert.deepEqual(v.themes.map((t) => t.name), ["Cybersecurity", "Nuclear"]);
  const cyber = v.themes[0];
  assert.deepEqual(cyber.etfs.map((e) => e.sym), ["CIBR", "BUG"]);   // HACK < 5 Mio
  assert.equal(cyber.median, 7);                                      // Median CIBR 8, BUG 6
  assert.equal(cyber.etfs[0].as, 100);                                // beste 1M unter allen ETFs
  assert.equal(v.total, 5);
  assert.equal(v.hidden.length, 1);
});

test("buildEtfView: nur Prio 1, nur Stage 2, Zeitraum", () => {
  assert.deepEqual(buildEtfView(data, { tf: "1M", minDvolM: 0, prio1: true }).themes.flatMap((t) => t.etfs.map((e) => e.sym)),
    ["CIBR", "HACK", "NLR", "URA"]);
  assert.deepEqual(buildEtfView(data, { tf: "1M", minDvolM: 0, stage2: true }).themes.flatMap((t) => t.etfs.map((e) => e.sym)),
    ["CIBR", "BUG", "HACK"]);
  const w = buildEtfView(data, { tf: "1W", minDvolM: 0 });
  assert.deepEqual(w.themes[0].etfs.map((e) => e.sym), ["BUG", "CIBR", "HACK"]);
});

test("Export", () => {
  const v = buildEtfView(data, { tf: "1M", minDvolM: 5 });
  assert.equal(etfTvText(v.themes), "###Cybersecurity\nCIBR\nBUG\n###Nuclear\nNLR\nURA\n");
  assert.equal(etfClipboard(v.themes), "CIBR,BUG,NLR,URA");
  assert.equal(etfTvText([]), "");
});
