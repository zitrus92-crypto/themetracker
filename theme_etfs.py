"""Themen-ETFs-Tab: docs/data/theme_etfs.json.

Laedt ~2 Jahre Tageskurse der kuratierten Themen-ETFs (etf_universe.THEMATIC_ETFS)
plus SPY als Datumsachse und rechnet nur die Kennzahlen, die der Tab zeigt:
Performance 1W/1M/3M/6M/12M, Ø $-Volumen, ADR/ATR, Abstand 52W-Hoch und die
Weinstein-Stage (Wochenschluesse, SMA 30W). Formeln wie zuvor in screener_data.py,
das samt Einzelaktien-Logik nur noch im privaten Repo liegt.
"""
import json
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path

from etf_universe import THEMATIC_ETFS

PATH = Path(__file__).parent / "docs" / "data" / "theme_etfs.json"
MIN_DVOL = 1e6          # darunter gilt eine Themen-ETF als illiquide und wird ausgeblendet
CFG = {
    "PERIOD": "2y", "BENCHMARK": "SPY",
    "PERF": {"p1w": 5, "p1m": 21, "p3m": 63, "p6m": 126, "p12m": 252},
    "DVOL": {"dv20": 20, "dv50": 50},
    "SMA": {"d50": 50, "d200": 200},
    "ADR_BARS": 20, "ATR_BARS": 14, "HIGH_BARS": 252, "MIN_SINCE_IPO": 5,
    "W_SMA": 30, "W_SLOPE": 4, "FLAT_PCT": 0.5,
    "EARLY_WEEKS": 13, "EARLY_MAX_PCT": 15.0,
    "PRIOR_RISE_WEEKS": 26, "PRIOR_RISE_PCT": 10.0,
}
FIELDS = ["px", "p1w", "p1m", "p3m", "p6m", "p12m", "dv20", "dv50", "d50", "d200",
          "adr", "atr", "dh", "nb", "w30", "w30s", "w30t", "stage"]


def _r(x, d=2):
    return None if x is None else round(x, d)


def _win(x, n, end=None):
    """Letzte n Werte (bis end exklusive), None bei Luecke/zu kurz."""
    end = len(x) if end is None else end
    if end - n < 0:
        return None
    w = x[end - n:end]
    return None if any(v is None for v in w) else w


def _weekly_closes(dates, c):
    """Schluss je ISO-Woche; laufende Woche nur, wenn der letzte Tag ein Freitag ist."""
    groups = []
    for d, x in zip(dates, c):
        if x is None:
            continue
        key = date.fromisoformat(d).isocalendar()[:2]
        if groups and groups[-1][0] == key:
            groups[-1] = (key, x)
        else:
            groups.append((key, x))
    if not groups:
        return []
    wc = [g[1] for g in groups]
    last = date.fromisoformat(dates[-1])
    done = groups[-1][0] != last.isocalendar()[:2] or last.weekday() == 4
    return wc if done else wc[:-1]


def _stage(dates, c, cfg=CFG):
    out = {"w30": None, "w30s": None, "w30t": None, "stage": None}
    wc = _weekly_closes(dates, c)
    n, s = cfg["W_SMA"], cfg["W_SLOPE"]
    if len(wc) < n + s:
        return out
    sma = [sum(wc[i - n + 1:i + 1]) / n for i in range(n - 1, len(wc))]
    now, prev = sma[-1], sma[-1 - s]
    out["w30"] = _r((wc[-1] / now - 1) * 100)
    out["w30s"] = _r((now / prev - 1) * 100)
    t = 0
    for k in range(len(sma) - 1, 0, -1):
        if sma[k] > sma[k - 1]:
            t += 1
        else:
            break
    out["w30t"] = t
    flat = abs(out["w30s"]) < cfg["FLAT_PCT"]
    above = out["w30"] > 0
    if not flat and out["w30s"] > 0 and above:
        early = t <= cfg["EARLY_WEEKS"] and out["w30"] <= cfg["EARLY_MAX_PCT"]
        out["stage"] = "2 früh" if early else "2 spät"
    elif not flat and out["w30s"] < 0 and not above:
        out["stage"] = "4"
    elif flat:
        pr = cfg["PRIOR_RISE_WEEKS"]
        risen = len(sma) > pr and now > sma[-1 - pr] * (1 + cfg["PRIOR_RISE_PCT"] / 100)
        out["stage"] = "3" if risen else "1"
    else:
        out["stage"] = "3" if out["w30s"] > 0 else "1"
    return out


def metrics(b: dict, cfg=CFG) -> dict | None:
    """Kennzahlen am letzten Bar oder None (kein letzter Close). b = {dates, c, h, l, v}."""
    # Benchmark kann schon einen Bar fuer heute haben, duenn gehandelte ETFs noch
    # nicht -> fehlende Bars am Ende abschneiden statt den ETF auszublenden.
    n = len(b["c"])
    while n and b["c"][n - 1] is None:
        n -= 1
    if 0 < n < len(b["c"]) and len(b["c"]) - n <= 3:
        b = {k: b[k][:n] for k in ("dates", "c", "h", "l", "v")}
    c, h, l, v, dates = b["c"], b["h"], b["l"], b["v"], b["dates"]
    if not c or c[-1] is None or c[-1] <= 0:
        return None
    last = c[-1]
    first = next(i for i, x in enumerate(c) if x is not None)
    avail = len(c) - first
    mn = cfg["MIN_SINCE_IPO"]

    def win(x, n):
        if avail >= n:
            return _win(x, n)
        return _win(x, avail) if avail >= mn else None

    out = {"px": _r(last), "nb": avail}
    for k, n in cfg["PERF"].items():
        base = c[-1 - n] if len(c) > n else None
        out[k] = _r((last / base - 1) * 100) if base else None
    for k, n in cfg["DVOL"].items():
        wc, wv = win(c, n), win(v, n)
        out[k] = round(sum(a * x for a, x in zip(wc, wv)) / len(wc)) if wc and wv else None
    for k, n in cfg["SMA"].items():
        w = _win(c, n)
        out[k] = _r((last / (sum(w) / n) - 1) * 100) if w else None
    wh, wl = win(h, cfg["ADR_BARS"]), win(l, cfg["ADR_BARS"])
    out["adr"] = (_r((sum(a / x for a, x in zip(wh, wl)) / len(wh) - 1) * 100)
                  if wh and wl and all(x > 0 for x in wl) else None)
    na = cfg["ATR_BARS"]
    if avail < na + 1 and avail >= mn:
        na = avail - 1
    th, tl, tc = _win(h, na), _win(l, na), _win(c, na + 1)
    if th and tl and tc:
        trs = [max(a - x, abs(a - pc), abs(x - pc)) for a, x, pc in zip(th, tl, tc[:-1])]
        out["atr"] = _r(sum(trs) / na / last * 100)
    else:
        out["atr"] = None
    hh = [x for x in h[-cfg["HIGH_BARS"]:] if x is not None]
    out["dh"] = _r((last / max(hh) - 1) * 100) if hh else None
    out.update(_stage(dates, c, cfg))
    return out


def build_out(rows: dict, universe: list, data_date: str, today: str, min_dvol=MIN_DVOL) -> dict:
    """Aktive Zeilen (Kennzahlen + Name/Thema/Prio) und ausgeblendete mit Grund."""
    out_rows, hidden = {}, []
    for e in universe:
        t, m = e["ticker"], rows.get(e["ticker"])
        if m is None:
            hidden.append({"t": t, "theme": e["theme"], "reason": "kein Kurs"})
        elif not m.get("dv20") or m["dv20"] < min_dvol:
            hidden.append({"t": t, "theme": e["theme"], "reason": "illiquide"})
        else:
            out_rows[t] = [m.get(f) for f in FIELDS] + [e["name"], e["theme"], e["priority"]]
    return {"schema_version": 1, "date": today, "data_date": data_date,
            "fields": FIELDS + ["name", "theme", "prio"], "rows": out_rows, "hidden": hidden}


def _download(tickers: list, cfg=CFG) -> dict:
    import yfinance as yf
    df = yf.download(tickers, period=cfg["PERIOD"], interval="1d", group_by="ticker",
                     auto_adjust=False, threads=True, progress=False)
    res = {}
    for tk in tickers:
        try:
            sub = df[tk] if len(tickers) > 1 else df
            if hasattr(sub.columns, "nlevels") and sub.columns.nlevels > 1:
                sub = sub.droplevel(0, axis=1)
            sub = sub.dropna(how="all")
        except (KeyError, TypeError):
            continue
        if sub.empty or sub["Close"].dropna().empty:
            continue

        def col(name):
            return [None if (x is None or (isinstance(x, float) and math.isnan(x))) else float(x)
                    for x in sub[name]]
        res[tk] = {"dates": [d.strftime("%Y-%m-%d") for d in sub.index],
                   "c": col("Close"), "h": col("High"), "l": col("Low"), "v": col("Volume")}
    return res


def _align(b: dict, master: list) -> dict:
    """Auf die SPY-Datumsachse legen; fehlende Tage -> None."""
    idx = {d: i for i, d in enumerate(b["dates"])}
    pick = lambda xs: [xs[idx[d]] if d in idx else None for d in master]
    return {"dates": master, "c": pick(b["c"]), "h": pick(b["h"]), "l": pick(b["l"]), "v": pick(b["v"])}


def build(universe=THEMATIC_ETFS, cfg=CFG) -> dict | None:
    """theme_etfs.json-Payload oder None (kein Benchmark -> alte Datei bleibt)."""
    bench = cfg["BENCHMARK"]
    got = {}
    for attempt in range(3):
        try:
            got = _download([bench], cfg)
        except Exception as e:
            print(f"    WARNING: {bench}-Abruf fehlgeschlagen ({e})")
        if bench in got:
            break
        time.sleep(20 * (attempt + 1))
    if bench not in got:
        return None
    master = got[bench]["dates"]
    tickers = [e["ticker"] for e in universe]
    try:
        bars = _download(tickers, cfg)
    except Exception as e:
        print(f"    WARNING: Themen-ETF-Abruf fehlgeschlagen ({e})")
        bars = {}
    # Yahoo liefert beim Sammelabruf oft nur einen Teil (Throttling) -> Rest in kleinen Paketen nachladen.
    # Letzte Runde einzeln: manche Ticker fehlen im Paket hartnaeckig, einzeln nie.
    for attempt, size in enumerate((10, 3, 1)):
        missing = [t for t in tickers if t not in bars]
        if not missing:
            break
        time.sleep(10 * (attempt + 1))
        for i in range(0, len(missing), size):
            chunk = missing[i:i + size]
            try:
                bars.update(_download(chunk, cfg))
            except Exception as e:
                print(f"    WARNING: Nachladen {chunk} fehlgeschlagen ({e})")
    if len(bars) < len(tickers) // 2:
        print(f"    WARNING: nur {len(bars)}/{len(tickers)} Themen-ETFs mit Kurs — alte Datei bleibt.")
        return None
    rows = {}
    for tk, b in bars.items():
        m = metrics(_align(b, master), cfg)
        if m is not None:
            rows[tk] = m
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = build_out(rows, universe, master[-1], today)
    print(f"    Themen-ETFs: {len(out['rows'])} aktiv, {len(out['hidden'])} ausgeblendet.")
    return out


def write() -> dict | None:
    out = build()
    if out is None:
        return None
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("    Saved theme_etfs.json")
    return out


def load_existing() -> dict | None:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    write()
