"""
Kennzahlen fuer den Screener-Reiter "AS Rating" (In Play).

Python liefert je Aktie nur Rohkennzahlen aus den 2y-Tagesreihen, die
leaders.py ohnehin laedt. AS-Perzentile, RS-Rating und die Filterlogik
rechnet docs/static/screener.js im Browser.

Market Cap = Aktienanzahl (Wochen-Cache via yfinance) x Schlusskurs.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from datetime import date

SCREEN_CFG = {
    "PERF": {"p1w": 5, "p1m": 21, "p3m": 63, "p6m": 126, "p12m": 252},
    "DVOL": {"dv20": 20, "dv50": 50},
    "SMA": {"d50": 50, "d200": 200},
    "SLOPE_SMA": 200,
    "SLOPE_BARS": 20,       # Steigung SMA200 = Veraenderung ueber 20 Handelstage in %
    "ADR_BARS": 20,
    "ATR_BARS": 14,
    "HIGH_BARS": 252,
    "MIN_SINCE_IPO": 5,     # junge Aktien: $-Vol/ADR/ATR ueber vorhandene Bars ab 5 Tagen
    "SHARES_MAX_AGE_DAYS": 7,
    "SHARES_MIN_COVERAGE": 0.5,
    "SHARES_WORKERS": 4,
    "SHARES_RETRY_WORKERS": 2,
    "SHARES_RETRY_SLEEP": 30,     # Sekunden Pause vor dem 2. Durchgang
}

FIELDS = ["px", "p1w", "p1m", "p3m", "p6m", "p12m", "dv20", "dv50",
          "d50", "d200", "s200", "adr", "atr", "dh", "nb"]


def _win(x, n, end=None):
    """Letzte n Werte (bis end exklusive), None bei Luecke/zu kurz."""
    end = len(x) if end is None else end
    if end - n < 0:
        return None
    w = x[end - n:end]
    return None if any(v is None for v in w) else w


def _r(x, d=2):
    return None if x is None else round(x, d)


def metrics(c, h, l, v, cfg=SCREEN_CFG):
    """Kennzahlen am letzten Bar oder None (kein letzter Close).

    Junge Aktien (Historie kuerzer als das Fenster, davor nur None = IPO):
    $-Vol, ADR und ATR ueber alle vorhandenen Bars ab MIN_SINCE_IPO. SMA,
    Steigung und Performance bleiben leer (Filter-Ausnahme im Browser).
    """
    if not c or c[-1] is None or c[-1] <= 0:
        return None
    last = c[-1]
    first = next(i for i, x in enumerate(c) if x is not None)
    avail = len(c) - first                       # Bars seit erstem Handelstag
    mn = cfg["MIN_SINCE_IPO"]

    def win(x, n):
        """Fenster n, bei junger Aktie alle vorhandenen Bars (>= mn)."""
        if avail >= n:
            return _win(x, n)
        return _win(x, avail) if avail >= mn else None

    out = {"px": _r(last), "nb": avail}
    for k, n in cfg["PERF"].items():
        base = c[-1 - n] if len(c) > n else None
        out[k] = _r((last / base - 1) * 100) if base else None
    for k, n in cfg["DVOL"].items():
        wc, wv = win(c, n), win(v, n)
        out[k] = round(sum(a * b for a, b in zip(wc, wv)) / len(wc)) if wc and wv else None
    for k, n in cfg["SMA"].items():
        w = _win(c, n)
        out[k] = _r((last / (sum(w) / n) - 1) * 100) if w else None
    n, k = cfg["SLOPE_SMA"], cfg["SLOPE_BARS"]
    now, prev = _win(c, n), _win(c, n, len(c) - k)
    out["s200"] = _r((sum(now) / sum(prev) - 1) * 100) if now and prev else None
    wh, wl = win(h, cfg["ADR_BARS"]), win(l, cfg["ADR_BARS"])
    out["adr"] = (_r((sum(a / b for a, b in zip(wh, wl)) / len(wh) - 1) * 100)
                  if wh and wl and all(b > 0 for b in wl) else None)
    na = cfg["ATR_BARS"]
    if avail < na + 1 and avail >= mn:
        na = avail - 1                            # junge Aktie: alle True Ranges seit IPO
    th, tl, tc = _win(h, na), _win(l, na), _win(c, na + 1)
    if th and tl and tc:
        trs = [max(a - b, abs(a - pc), abs(b - pc)) for a, b, pc in zip(th, tl, tc[:-1])]
        out["atr"] = _r(sum(trs) / na / last * 100)
    else:
        out["atr"] = None
    hh = [x for x in h[-cfg["HIGH_BARS"]:] if x is not None]
    out["dh"] = _r((last / max(hh) - 1) * 100) if hh else None
    return out


def _yf_shares(tk):
    import yfinance as yf
    fi = yf.Ticker(tk).fast_info
    s = fi.get("shares") if hasattr(fi, "get") else getattr(fi, "shares", None)
    return int(s) if s else None


def _fetch_many(tickers, fetcher, cfg):
    """{tk: n} fuer alle Ticker mit Wert. Fehlgeschlagene Abrufe (Exception,
    z. B. Yahoo-Drosselung) bekommen nach einer Pause einen zweiten Durchgang
    mit weniger Parallelitaet; None = keine Daten, kein Retry."""
    got, failed = {}, []

    def _one(tk):
        try:
            return tk, fetcher(tk), False
        except Exception:
            return tk, None, True

    def _run(todo, workers):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for fut in as_completed([pool.submit(_one, tk) for tk in todo]):
                tk, n, err = fut.result()
                if n:
                    got[tk] = n
                elif err:
                    failed.append(tk)

    _run(tickers, cfg["SHARES_WORKERS"])
    if failed:
        retry, failed[:] = list(failed), []
        time.sleep(cfg["SHARES_RETRY_SLEEP"])
        _run(retry, cfg["SHARES_RETRY_WORKERS"])
        if failed:
            print(f"    WARNING: Aktienanzahl fuer {len(failed)} Ticker auch im 2. Durchgang gescheitert.")
    return got


def fetch_shares(tickers, prev, today, cfg=SCREEN_CFG, fetcher=None):
    """Cache {"date", "shares": {tk: n}}.

    Frischer Cache (< SHARES_MAX_AGE_DAYS): nur fehlende Ticker nachholen
    (Datum bleibt). Sonst Neuabruf aller; Fehlschlaege behalten den alten
    Wert; bei zu geringer Abdeckung bleibt der alte Cache komplett stehen.
    """
    prev = prev or {}
    old = dict(prev.get("shares") or {})
    fresh = False
    if prev.get("date"):
        age = (date.fromisoformat(today) - date.fromisoformat(prev["date"])).days
        fresh = age < cfg["SHARES_MAX_AGE_DAYS"]
    todo = [tk for tk in tickers if tk not in old] if fresh else list(tickers)
    if not todo:
        return prev
    got = _fetch_many(todo, fetcher or _yf_shares, cfg)
    if fresh:
        return {"date": prev["date"], "shares": {**old, **got}} if got else prev
    if len(got) < cfg["SHARES_MIN_COVERAGE"] * len(todo):
        print(f"    WARNING: Aktienanzahl nur fuer {len(got)}/{len(todo)} Ticker — alter Cache bleibt.")
        return prev
    shares = {tk: got.get(tk, old.get(tk)) for tk in set(todo) | set(old) if got.get(tk, old.get(tk))}
    return {"date": today, "shares": shares}


def build_out(rows, shares, industry_of, data_date, today):
    """Kompakte Ausgabe: fields + rows als Arrays (Reihenfolge = fields)."""
    fields = FIELDS + ["mcap", "ind"]
    out_rows = {}
    for tk, m in rows.items():
        n = shares.get(tk)
        mcap = round(n * m["px"]) if n and m.get("px") else None
        out_rows[tk] = [m.get(f) for f in FIELDS] + [mcap, industry_of.get(tk)]
    return {"schema_version": 1, "date": today, "data_date": data_date,
            "fields": fields, "rows": out_rows}
