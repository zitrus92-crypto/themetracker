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

import glb

SCREEN_CFG = {
    "PERF": {"p1w": 5, "p1m": 21, "p3m": 63, "p6m": 126, "p12m": 252},
    "DVOL": {"dv20": 20, "dv50": 50},
    "SMA": {"d50": 50, "d200": 200},
    "SLOPE_SMA": 200,
    "SLOPE_BARS": 20,       # Steigung SMA200 = Veraenderung ueber 20 Handelstage in %
    "ADR_BARS": 20,
    "ATR_BARS": 14,
    "HIGH_BARS": 252,
    "MIN_SINCE_IPO": 5,
    # Weinstein (Wochenschluesse, angebrochene Woche ignoriert)
    "W_SMA": 30, "W_SLOPE": 4, "MRS_WEEKS": 52,
    "FLAT_PCT": 0.5,        # |Steigung SMA30W ueber 4 Wochen| darunter = flach (Stage 1/3)
    "EARLY_WEEKS": 13, "EARLY_MAX_PCT": 15.0,
    "GDR_TOL": 0.2,         # Gap Down Reversal: Schluss darf so viel % unter Vortagesschluss liegen (Meeting Lines)
    "LSR_CAP": 99.0,
    # Pinbar (Liberty Signal "Leading Stocks pinbar"): Kerze + Einstiegsbedingungen
    "PIN": {"BODY_MAX": 33.0, "SWIPE": 6, "EMA": 8, "HEAD_BARS": 15, "STOP_MIN": 2.0},        # Unterer Schatten / Koerper bei Doji (Koerper ~0) gedeckelt
    "PRIOR_RISE_WEEKS": 26, "PRIOR_RISE_PCT": 10.0,   # flach nach Anstieg -> Stage 3
    # Bull Snort (Oliver Kell, Deepvue-Scan): alle Regeln am selben Tag
    "BULL_SNORT": {"DAYS": 20, "MIN_PX": 5.0, "RV": 3.0, "RV_BARS": 20, "CHG": 3.0,
                   "DVOL": 20e6, "DCR": 50.0},
    "EMA": [8, 10, 20, 21, 50, 65], "SMA_D": [10, 20, 50, 150, 200], "SMA_W": [10, 30, 40],     # junge Aktien: $-Vol/ADR/ATR ueber vorhandene Bars ab 5 Tagen
    "SHARES_MAX_AGE_DAYS": 7,
    "SHARES_MIN_COVERAGE": 0.5,
    "SHARES_WORKERS": 4,
    "SHARES_RETRY_WORKERS": 2,
    "SHARES_RETRY_SLEEP": 30,     # Sekunden Pause vor dem 2. Durchgang
}

MA_KEYS = ["m_e8", "m_e10", "m_e20", "m_e21", "m_e50", "m_e65", "m_s10", "m_s20", "m_s50", "m_s150",
           "m_s200", "m_w10", "m_w30", "m_w40"]
FIELDS = ["px", "p1w", "p1m", "p3m", "p6m", "p12m", "dv20", "dv50",
          "d50", "d200", "s200", "adr", "atr", "dh", "nb",
          "w30", "w30s", "w30t", "mrs", "stage",
          "chg1d", "rv20", "dvd", "dcr", "bs_last", "bs_n",
          "ins", "rngadr", "lsr", "gdr", "pin", "stp"] + MA_KEYS


def _win(x, n, end=None):
    """Letzte n Werte (bis end exklusive), None bei Luecke/zu kurz."""
    end = len(x) if end is None else end
    if end - n < 0:
        return None
    w = x[end - n:end]
    return None if any(v is None for v in w) else w


def _r(x, d=2):
    return None if x is None else round(x, d)


def metrics(c, h, l, v, cfg=SCREEN_CFG, dates=None, bench=None, o=None):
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
    d = day_values(c, h, l, v, -1, cfg)
    out["chg1d"], out["rv20"], out["dcr"] = _r(d["chg"]), _r(d["rv"]), _r(d["dcr"], 1)
    out["dvd"] = round(d["dvd"]) if d["dvd"] is not None else None
    ev = bull_snorts(dates, c, h, l, v, cfg=cfg)
    out["bs_last"] = (len(c) - 1 - ev[0]["i"]) if ev else None
    out["bs_n"] = len(ev)
    out["_bs"] = ev          # Einzelereignisse fuer bull_snorts.json (nicht in FIELDS)
    out.update(candle_values(o, c, h, l, out["adr"], cfg))
    out.update(weinstein(dates, c, bench, cfg))
    out.update(ma_values(dates, c, cfg))
    return out


def _ema_last(x, n):
    """EMA(n) am letzten Wert; braucht >= 2n Werte (Einschwingen), Seed = SMA der ersten n."""
    if len(x) < 2 * n:
        return None
    a = 2.0 / (n + 1)
    e = sum(x[:n]) / n
    for val in x[n:]:
        e = a * val + (1 - a) * e
    return e


def _trailing(c):
    """Zusammenhaengende gueltige Schluesse am Ende der Reihe."""
    out = []
    for x in reversed(c):
        if x is None:
            break
        out.append(x)
    return out[::-1]


def _weekly_closes(dates, c):
    """Wochenschluesse (letzter gueltiger Close je ISO-Woche), nur abgeschlossene Wochen."""
    wc, _, done = glb.weekly(dates, c, None)
    return wc if done else wc[:-1], glb._week_groups(dates, c, None)


def weinstein(dates, c, bench, cfg=SCREEN_CFG):
    """Stage-Kennzahlen auf Wochenbasis (eigene Auslegung nach Stan Weinstein)."""
    out = {"w30": None, "w30s": None, "w30t": None, "mrs": None, "stage": None}
    if not dates:
        return out
    wc, groups = _weekly_closes(dates, c)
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
    if bench:
        b_keys = {}
        for key, bc, *_ in glb._week_groups(dates, bench, None):
            b_keys[key] = bc
        keys = [g[0] for g in groups][:len(wc)]
        ratio = [x / b_keys[k] for x, k in zip(wc, keys) if b_keys.get(k)]
        m = cfg["MRS_WEEKS"]
        if len(ratio) >= m:
            out["mrs"] = _r((ratio[-1] / (sum(ratio[-m:]) / m) - 1) * 100)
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
        # steigende Linie, Kurs darunter -> Topbildung (3); fallende Linie, Kurs darueber -> Bodenbildung (1)
        out["stage"] = "3" if out["w30s"] > 0 else "1"
    return out


def ma_values(dates, c, cfg=SCREEN_CFG):
    """MAs relativ zum Kurs: (MA / Kurs - 1) * 100. Groesserer Wert = hoeherer MA."""
    tr = _trailing(c)
    last = c[-1]
    out = {}
    for n in cfg["EMA"]:
        e = _ema_last(tr, n)
        out[f"m_e{n}"] = _r((e / last - 1) * 100) if e else None
    for n in cfg["SMA_D"]:
        out[f"m_s{n}"] = _r((sum(tr[-n:]) / n / last - 1) * 100) if len(tr) >= n else None
    wc = _weekly_closes(dates, c)[0] if dates else []
    for n in cfg["SMA_W"]:
        out[f"m_w{n}"] = _r((sum(wc[-n:]) / n / last - 1) * 100) if len(wc) >= n else None
    return out


def candle_values(o, c, h, l, adr, cfg=SCREEN_CFG):
    """Kerzen-Trigger am letzten Bar (Playbook-Setups nach Jack Corsellis):
    ins    = Inside Day (Hoch <= Vortageshoch und Tief >= Vortagestief), 1/0
    rngadr = Tagesspanne (H/L - 1 in %) als Vielfaches der ADR % (eng < ~0,6)
    lsr    = unterer Schatten / Koerper (Hammer >= 2, Takuri >= 3, Doji = Deckel)
    gdr    = Gap Down Reversal, 1/0: Vortag rot, Eroeffnung unter Vortagesschluss,
             Tag gruen, Schluss mindestens auf Vortagesschluss (GDR_TOL Toleranz).
    Fehlende Daten -> None."""
    out = {"ins": None, "rngadr": None, "lsr": None, "gdr": None, "pin": None, "stp": None}
    n = len(c)
    if n < 1 or None in (c[-1], h[-1], l[-1]):
        return out
    if n >= 2 and h[-2] is not None and l[-2] is not None:
        out["ins"] = int(h[-1] <= h[-2] and l[-1] >= l[-2])
    if adr and l[-1] > 0:
        out["rngadr"] = _r((h[-1] / l[-1] - 1) * 100 / adr)
    op = o[-1] if o else None
    if op is None:
        return out
    body = abs(c[-1] - op)
    low_sh = min(c[-1], op) - l[-1]
    if h[-1] > l[-1]:
        cap = cfg["LSR_CAP"]
        out["lsr"] = _r(min(cap, low_sh / body)) if body > 0 else (cap if low_sh > 0 else 0.0)
    out.update(pin_values(op, c, h, l, cfg))
    if n >= 2 and o[-2] is not None and c[-2] is not None:
        out["gdr"] = int(c[-2] < o[-2] and op < c[-2] and c[-1] > op
                         and c[-1] >= c[-2] * (1 - cfg["GDR_TOL"] / 100))
    return out


def pin_values(op, c, h, l, cfg=SCREEN_CFG):
    """Pinbar am letzten Bar (Liberty Signal, Leading Stocks pinbar, Einstiegsseite):
    gezackte Kerze (Schluss strikt ueber Spannenmitte, |C-O| <= 33 % der Spanne),
    Six-bar swipe (Tief strikt unter allen Tiefs der 6 Vortage), Beruehrung EMA 8
    (Tief <= EMA8 <= Hoch), Platz bis zum hoechsten Hoch der 15 Vortage >= 1R
    (R = Schluss - Tief) und Stop (Schluss - Tief) / Schluss > 2 %.
    stp = Stop-Abstand in %. Trend-/Scan-Filter (EMA 8 > 20 > 50, RS ...) setzt der Screener."""
    pc = cfg["PIN"]
    out = {"pin": None, "stp": None}
    cl, hi, lo = c[-1], h[-1], l[-1]
    if None in (cl, hi, lo) or cl <= 0:
        return out
    out["stp"] = _r((cl - lo) / cl * 100)
    k, hb = pc["SWIPE"], pc["HEAD_BARS"]
    prev_l, prev_h = l[-1 - k:-1], h[-1 - hb:-1]
    ema = _ema_last(_trailing(c), pc["EMA"])
    if op is None or hi <= lo or len(prev_l) < k or len(prev_h) < hb or ema is None             or any(x is None for x in prev_l + prev_h):
        return out
    rng = hi - lo
    tailed = cl > lo + rng / 2 and abs(cl - op) <= rng * pc["BODY_MAX"] / 100
    swipe = lo < min(prev_l)
    touch = lo <= ema <= hi
    head = max(prev_h) - cl >= cl - lo
    stop = (cl - lo) / cl * 100 > pc["STOP_MIN"]
    out["pin"] = int(tailed and swipe and touch and head and stop)
    return out


def day_values(c, h, l, v, i, cfg=SCREEN_CFG):
    """Tageswerte an Index i: % Veraenderung, RV (Volumen / Ø der RV_BARS Vortage),
    Tages-$-Volumen, DCR in %. Fehlende Teile -> None."""
    n = len(c)
    i = i % n
    bs = cfg["BULL_SNORT"]
    out = {"chg": None, "rv": None, "dvd": None, "dcr": None}
    if c[i] is None:
        return out
    if i > 0 and c[i - 1]:
        out["chg"] = (c[i] / c[i - 1] - 1) * 100
    k = bs["RV_BARS"]
    prior = v[i - k:i] if i >= k else None
    if v[i] is not None and prior and all(x is not None for x in prior) and sum(prior) > 0:
        out["rv"] = v[i] / (sum(prior) / k)
    if v[i] is not None:
        out["dvd"] = c[i] * v[i]
    if h[i] is not None and l[i] is not None and h[i] > l[i]:
        out["dcr"] = (c[i] - l[i]) / (h[i] - l[i]) * 100
    return out


def bull_snorts(dates, c, h, l, v, days=None, cfg=SCREEN_CFG):
    """Bull Snorts der letzten `days` Handelstage, neueste zuerst."""
    bs = cfg["BULL_SNORT"]
    days = days or bs["DAYS"]
    n = len(c)
    ev = []
    for i in range(max(0, n - days), n):
        d = day_values(c, h, l, v, i, cfg)
        if None in d.values() or c[i] is None:
            continue
        q = {k: round(x, 4) for k, x in d.items()}      # Gleitkomma: 3,0000000001 % ist nicht > 3 %
        if (c[i] > bs["MIN_PX"] and q["rv"] > bs["RV"] and q["chg"] > bs["CHG"]
                and q["dvd"] > bs["DVOL"] and q["dcr"] > bs["DCR"]):
            ev.append({"date": dates[i] if dates else i, "i": i, "close": _r(c[i]), "chg": _r(d["chg"]),
                       "rv": _r(d["rv"]), "dvd": round(d["dvd"]), "dcr": _r(d["dcr"], 1),
                       "low": _r(l[i])})
    return ev[::-1]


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


ETF_MIN_DVOL = 1e6     # darunter gilt eine Themen-ETF als illiquide und wird ausgeblendet


def build_etf_out(rows, universe, data_date, today, min_dvol=ETF_MIN_DVOL):
    """Themen-ETFs: aktive Zeilen (Kennzahlen + Name/Thema/Prio) und ausgeblendete
    mit Grund (kein Kurs am letzten Tag / illiquide). Automatische Wartung."""
    fields = FIELDS + ["name", "theme", "prio"]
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
            "fields": fields, "rows": out_rows, "hidden": hidden}


def build_bs_out(rows, industry_of, data_date, today, cfg=SCREEN_CFG):
    """Bull-Snort-Ereignisse aller Aktien: neuestes Datum zuerst, je Tag nach RV."""
    events = []
    for t, m in rows.items():
        for e in m.get("_bs") or []:
            events.append({"t": t, **{k: x for k, x in e.items() if k != "i"},
                           "px": m.get("px"), "ind": industry_of.get(t)})
    events.sort(key=lambda e: (e["date"], e["rv"] or 0), reverse=True)
    return {"schema_version": 1, "date": today, "data_date": data_date,
            "days": cfg["BULL_SNORT"]["DAYS"], "cfg": cfg["BULL_SNORT"], "events": events}
