"""
Leading-Stocks-Tab: Konstituenten je Theme + kompakte Kursreihen.

Python liefert hier bewusst NUR Rohdaten - alle Kennzahlen (RS, Breadth,
Leader-Watchlist, Trigger ...) rechnet docs/static/leadersMetrics.js, alle
Schwellen/Gewichte stehen in docs/static/config.js. Gleiche Teilung wie bei
themeMetrics.js: eine einzige Implementierung der Mathematik, im Client.

Zwei Dateien unter docs/data/ (GitHub Pages serviert nur docs/):

  theme_constituents.json - je Theme ALLE Finviz-Mitglieder als
      EXCHANGE:SYMBOL, 1:1 wie Finviz sie zuordnet (auch Mehrfach-
      Zuordnungen), "source": "finviz_theme". "memberships" zaehlt je Ticker,
      in wie vielen Themes Finviz ihn fuehrt. Optionaler Abschnitt "overrides"
      ({theme: {"tickers": [...]}}) ersetzt die Auto-Liste eines Themes,
      "source": "manual". Er bleibt bei jedem Lauf erhalten - Notausstieg,
      keine Pflegepflicht.

  leaders_bars.json - Tages-Kursreihen der Konstituenten + SPY, alle auf
      die SPY-Handelstage ausgerichtet. Fehlt ein Tag fuer einen Ticker,
      steht dort null - es wird nie interpoliert.
      Dazu "rs_universe": je Aktie des breiten Finviz-Industry-Universums
      (~5.600 Ticker) die vier Renditen ROC 63/126/189/252 und das
      Ø Dollarvolumen 50 Tage. Daraus bildet der Client das RS-Perzentil wie
      in der Performer Study (dort: Russell 3000) - die Gewichte und die
      Universums-Groesse stehen in config.js, nicht hier.
"""
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import glb
import screener_data
from etf_universe import THEMATIC_ETFS

DATA_DIR = Path(__file__).parent / "docs" / "data"
CONSTITUENTS_PATH = DATA_DIR / "theme_constituents.json"
BARS_PATH = DATA_DIR / "leaders_bars.json"
IPO_PATH = DATA_DIR / "ipo_bars.json"
GLB_PATH = DATA_DIR / "glb.json"
SCREENER_PATH = DATA_DIR / "screener.json"
SHARES_PATH = DATA_DIR / "shares_cache.json"
THEME_ETF_PATH = DATA_DIR / "theme_etfs.json"
BULL_SNORT_PATH = DATA_DIR / "bull_snorts.json"
GLB_SOURCE = "https://wishingwealthblog.com/glossary/"

SCHEMA_VERSION = 3   # v2: o/l/v ueber SHORT_BARS=57, rs_universe; v3: inplay_universe

LEADERS_CONFIG = {
    # -- Konstituenten -------------------------------------------------------
    # Keine Auswahl, keine Kappung: Konstituenten = Finviz-Mitglieder 1:1.
    "MIN_CONSTITUENTS": 5,     # darunter: Theme wird mit "thin": true markiert

    # -- Kursdaten -----------------------------------------------------------
    "BENCHMARK": "SPY",
    "PERIOD": "2y",
    # Close + High: 378 Bars (~1,5 Jahre). 252 fuer das 52W-Hoch, der Rest ist
    # das Fenster, in dem first_to_high ein Theme-Tief samt neuem Hoch suchen
    # kann (126 Tage).
    "LONG_BARS": 378,
    # Open/Low/Volumen: 57 Bars. RVOL und EP-Gap messen gegen den Ø der
    # 50 Vortage (Performer Study: "≥ 3× Volumen (SMA50)"), und das EP-Fenster
    # umfasst 6 Tage -> der aelteste braucht selbst 50 Vortage: 50 + 6 + 1.
    # RMV = ATR5/ATR50 braucht 50 True Ranges + Vortages-Close.
    "SHORT_BARS": 57,
    "CHUNK": 150,
    "EXCHANGE_WORKERS": 8,
    "EARNINGS_WORKERS": 8,     # yfinance .calendar, einmal pro Tag

    # -- RS-Universum --------------------------------------------------------
    "RS_ROCS": [63, 126, 189, 252],
    "RS_DVOL_BARS": 50,
    "RS_MIN_PRICE": 1.0,       # wie die Studie: unadjustierter Kurs >= 1 $

    # -- In-Play-Universum (Unterreiter Day/Swing/Position) -------------------
    # Eigene Zeilenmenge neben rs_universe: kurze Mindesthistorie, damit
    # junge Aktien/IPOs drin bleiben; kein Kurs-Gate (filtert der Client).
    "INPLAY_MIN_BARS": 50,
    "INPLAY_DVOL_BARS": 50,
    "INPLAY_ATR_BARS": 14,

    # -- IPO-Unterreiter (Neulinge <= 365 Kalendertage) ------------------------
    # Rohreihen ab erstem Handelstag; Pivots/Status/Ampel rechnet ipoMetrics.js.
    "IPO_WINDOW_DAYS": 365,
    "IPO_EXCLUDE_INDUSTRIES": ["Shell Companies"],   # SPAC-Maentel kleben bei ~10 $
    "IPO_ETF": "IPO",                                # Renaissance IPO ETF (Kontrolle)
}

# yfinance fast_info.exchange -> TradingView-Praefix
EXCHANGE_MAP = {
    "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "NAS": "NASDAQ",
    "NYQ": "NYSE", "NYS": "NYSE",
    "ASE": "AMEX", "AMEX": "AMEX", "PCX": "AMEX",   # NYSE Arca fuehrt TV als AMEX
    "BTS": "CBOE", "CBO": "CBOE",
    "PNK": "OTC", "OQB": "OTC", "OQX": "OTC",
}


def tv_exchange(code):
    """yfinance-Boersencode -> TradingView-Praefix, None wenn unbekannt."""
    return EXCHANGE_MAP.get((code or "").upper())


def tv_symbol(symbol, exchange):
    """EXCHANGE:SYMBOL; ohne bekannte Boerse nur das Symbol (nie geraten)."""
    tv = symbol.replace("-", ".")   # yfinance BRK-B -> TradingView BRK.B
    return f"{exchange}:{tv}" if exchange else tv


def _round_px(x):
    if x is None:
        return None
    return round(x, 2) if abs(x) >= 1 else round(x, 4)


def membership_counts(themes: dict) -> dict:
    """{ticker: Anzahl Themes, in denen Finviz ihn fuehrt}."""
    counts: dict = {}
    for row in themes.values():
        for tk in set(row.get("tickers") or []):
            counts[tk] = counts.get(tk, 0) + 1
    return counts


def select_constituents(themes: dict, overrides: dict, cfg: dict = LEADERS_CONFIG):
    """{theme: {"source", "tickers": [symbol...], "members_total", "thin"}}.

    Auto: alle Finviz-Mitglieder in Finviz-Reihenfolge, 1:1 - auch Ticker,
    die Finviz mehreren Themes zuordnet, und Ticker ohne Kursdaten (die
    erscheinen im Tab als n/a statt still zu verschwinden). Overrides gewinnen.
    """
    out = {}
    for name, row in themes.items():
        members = list(dict.fromkeys(row.get("tickers") or []))
        ov = (overrides or {}).get(name)
        if ov and ov.get("tickers"):
            picked = [s.split(":")[-1] for s in ov["tickers"]]
            source = "manual"
        else:
            picked = members
            source = "finviz_theme"
        out[name] = {
            "source": source,
            "tickers": picked,
            "members_total": len(members),
            "thin": len(picked) < cfg["MIN_CONSTITUENTS"],
        }
    return out


def align(dates_master: list, dates: list, values: list):
    """Werte auf die Master-Daten legen; fehlende Tage -> None (keine Interpolation)."""
    m = dict(zip(dates, values))
    return [m.get(d) for d in dates_master]


def rs_summary(c: list, v: list, cfg: dict = LEADERS_CONFIG):
    """[ROC63, ROC126, ROC189, ROC252, Ø$-Vol50] fuer das RS-Universum.

    None, sobald ein Wert fehlt (zu kurze Historie, Luecke am Stichtag,
    Kurs unter RS_MIN_PRICE) - solche Aktien zaehlen nicht ins Perzentil.
    Rohwerte, keine Gewichtung: die steht in config.js.
    """
    last = c[-1] if c else None
    if last is None or last < cfg["RS_MIN_PRICE"]:
        return None
    rocs = []
    for n in cfg["RS_ROCS"]:
        if len(c) <= n or c[-1 - n] is None or c[-1 - n] <= 0:
            return None
        rocs.append(round((last / c[-1 - n] - 1) * 100, 2))
    k = cfg["RS_DVOL_BARS"]
    pairs = list(zip(c[-k:], v[-k:]))
    if len(pairs) < k or any(a is None or b is None for a, b in pairs):
        return None
    dvol = sum(a * b for a, b in pairs) / k
    return rocs + [round(dvol)]


def inplay_summary(c: list, h: list, l: list, v: list, cfg: dict = LEADERS_CONFIG):
    """[Ø$-Vol50, ATR14 in %] fuer das In-Play-Universum.

    Betrachtet nur die letzten INPLAY_MIN_BARS Bars; eine Luecke darin oder
    zu kurze Historie -> None. Kein Kurs-Gate (anders als rs_summary).
    """
    k = cfg["INPLAY_MIN_BARS"]
    if min(len(c), len(h), len(l), len(v)) < k:
        return None
    win = [s[-k:] for s in (c, h, l, v)]
    if any(x is None for s in win for x in s):
        return None
    wc, wh, wl, wv = win
    last = wc[-1]
    if last <= 0:
        return None
    nd = cfg["INPLAY_DVOL_BARS"]
    dvol = sum(a * b for a, b in zip(wc[-nd:], wv[-nd:])) / nd
    na = cfg["INPLAY_ATR_BARS"]
    trs = [max(wh[i] - wl[i], abs(wh[i] - wc[i - 1]), abs(wl[i] - wc[i - 1]))
           for i in range(k - na, k)]
    return [round(dvol), round(sum(trs) / na / last * 100, 2)]


def first_bar_index(c: list):
    """Index des ersten Bars mit Close, None wenn es keinen gibt."""
    return next((i for i, x in enumerate(c) if x is not None), None)


def ipo_series(a: dict, master: list, cutoff: str, cfg: dict = LEADERS_CONFIG):
    """Kompakte Reihen ab erstem Handelstag, wenn dieser >= cutoff liegt.

    Erster Bar am Anfang der Master-Achse = Historie reicht weiter zurueck als
    der Download -> kein Neuling.
    """
    i = first_bar_index(a["c"])
    if i is None or i == 0 or master[i] < cutoff:
        return None
    return {
        "first": master[i],
        "o": [_round_px(x) for x in a["o"][i:]],
        "h": [_round_px(x) for x in a["h"][i:]],
        "l": [_round_px(x) for x in a["l"][i:]],
        "c": [_round_px(x) for x in a["c"][i:]],
        "v": [None if x is None else int(x) for x in a["v"][i:]],
    }


def ipo_cutoff(master: list, cfg: dict = LEADERS_CONFIG) -> str:
    """Erstes Datum des IPO-Fensters (letzter Master-Tag - IPO_WINDOW_DAYS)."""
    from datetime import date, timedelta
    last = date.fromisoformat(master[-1])
    return (last - timedelta(days=cfg["IPO_WINDOW_DAYS"])).isoformat()


def fetch_monthly(tickers: list, cfg: dict = LEADERS_CONFIG):
    """{ticker: [Monatsbars]} (glb.monthly_from_df) oder None bei Totalausfall.

    Voller Verlauf (period=max), sequenzielle Bloecke. Ein fehlgeschlagener
    Block fehlt nur selbst; ist gar kein Block erfolgreich, None.
    """
    t0 = time.time()
    try:
        import yfinance as yf
        out = {}
        ok = 0
        chunks = [tickers[i:i + cfg["CHUNK"]] for i in range(0, len(tickers), cfg["CHUNK"])]
        for i, chunk in enumerate(chunks, 1):
            got_any = False
            try:
                df = yf.download(chunk, period="max", interval="1mo", auto_adjust=False,
                                 group_by="ticker", threads=True, progress=False)
                for tk in chunk:
                    try:
                        sub = df[tk] if len(chunk) > 1 else df
                        if hasattr(sub.columns, "nlevels") and sub.columns.nlevels > 1:
                            sub = sub.droplevel(0, axis=1)
                        sub = sub.dropna(how="all")
                        if sub.empty:
                            continue
                        m = glb.monthly_from_df(sub)
                        if m:
                            out[tk] = m
                            got_any = True
                    except (KeyError, TypeError):
                        continue
                ok += 1 if got_any else 0
            except Exception as e:
                print(f"      WARNING: GLB-Monatsblock {i}/{len(chunks)} fehlgeschlagen ({e})")
        if not out or ok == 0 or len(out) < 0.5 * len(tickers):
            print(f"      WARNING: GLB-Monatsdaten unzureichend ({len(out)}/{len(tickers)}) - verworfen")
            return None
        print(f"      GLB Monatsdaten: {len(out)}/{len(tickers)} Ticker in {time.time() - t0:.0f}s")
        return out
    except Exception as e:
        print(f"      WARNING: GLB-Monatsabruf fehlgeschlagen ({e})")
        return None


def fetch_bars_and_universe(keep: list, broad: list, cfg: dict = LEADERS_CONFIG,
                            ipo_set: set | None = None, glb_fetch=None,
                            scr_set: set | None = None):
    """(master_dates, bars, rs_universe, inplay_universe, ipo, etf, glb_rows).

    glb_fetch = Callable -> {ticker: Monatsbars} | None (fetch_monthly). Wird
            erst NACH dem erfolgreichen Benchmark-Abruf aufgerufen, damit der
            grosse Monatsabruf (Yahoo-Drosselung) nie SPY und damit den ganzen
            Leaders-Lauf kostet; Fehler -> glb_rows = None (kein GLB).

    ipo_set = Kandidaten fuer den IPO-Reiter (Industry-Universum ohne
            ausgeschlossene Industries); ipo = {ticker: ipo_series(...)},
            etf = aligned Reihen des IPO-ETF oder None.

    keep  = Theme-Konstituenten: volle Reihen (c/h/o/l/v), fehlende werden
            einzeln nachgeholt.
    broad = RS-Universum: nur rs_summary() je Ticker, Rohreihen werden sofort
            verworfen (5.600 x 500 Tage voll im Speicher waeren ~0,5 GB).
    Gleiche Blocklogik wie setups.fetch_bars (sequenzielle Bulk-Bloecke), aber
    mit erhaltenem Datumsindex statt dropna(), damit Luecken None bleiben.
    """
    import yfinance as yf

    def _download(chunk):
        df = yf.download(
            chunk, period=cfg["PERIOD"], interval="1d", group_by="ticker",
            auto_adjust=False, threads=True, progress=False,
        )
        res = {}
        for tk in chunk:
            try:
                sub = df[tk] if len(chunk) > 1 else df
                if hasattr(sub.columns, "nlevels") and sub.columns.nlevels > 1:
                    sub = sub.droplevel(0, axis=1)
                sub = sub.dropna(how="all")
            except (KeyError, TypeError):
                continue
            if sub.empty or sub["Close"].dropna().empty:
                continue
            ds = [d.strftime("%Y-%m-%d") for d in sub.index]

            def col(name):
                return [None if (x is None or (isinstance(x, float) and math.isnan(x))) else float(x)
                        for x in sub[name]]
            res[tk] = {"dates": ds, "c": col("Close"), "h": col("High"), "o": col("Open"),
                       "l": col("Low"), "v": col("Volume")}
        return res

    # Benchmark mit Wiederholung: ohne SPY gibt es keine Datumsachse, und ein
    # einzelner leerer Yahoo-Response (lokal am 03.10.2026 direkt nach einem
    # grossen Abruf beobachtet) wuerde sonst den ganzen Tageslauf kosten.
    bench = cfg["BENCHMARK"]
    got_bench = {}
    for attempt in range(3):
        try:
            got_bench = _download([bench])
        except Exception as e:
            print(f"      WARNING: {bench}-Abruf fehlgeschlagen ({e})")
        if bench in got_bench:
            break
        time.sleep(20 * (attempt + 1))
    if bench not in got_bench:
        raise RuntimeError(f"Benchmark {bench} ohne Kursdaten (3 Versuche)")
    master = got_bench[bench]["dates"]

    glb_monthly = None
    if glb_fetch is not None:
        try:
            glb_monthly = glb_fetch()
        except Exception as e:
            print(f"      WARNING: GLB-Monatsdaten nicht verfuegbar ({e})")

    def _aligned(r):
        return {k: align(master, r["dates"], r[k]) for k in ("c", "h", "o", "l", "v")}

    keep_set = set(keep)
    bars = {bench: _aligned(got_bench[bench])}
    universe = {}
    inplay = {}
    ipo = {}
    etf = {}
    glb_rows = {}
    scr_rows = {}                 # Screener "AS Rating": Kennzahlen je Aktie
    scr_set = scr_set or set()
    ipo_set = ipo_set or set()
    etf_sym = cfg["IPO_ETF"]
    cutoff = ipo_cutoff(master, cfg)

    def _absorb(got):
        for tk, r in got.items():
            a = _aligned(r)
            if tk in keep_set:
                bars[tk] = a
            if tk in broad_set:
                s = rs_summary(a["c"], a["v"], cfg)
                if s is not None:
                    universe[tk] = s
            ip = inplay_summary(a["c"], a["h"], a["l"], a["v"], cfg)
            if ip is not None:
                inplay[tk] = ip
            # Eigener try: ein Fehler hier darf nie den Block der RS-/In-Play-
            # Daten kosten.
            try:
                if tk == etf_sym:
                    etf["a"] = a
                elif tk in ipo_set:
                    s = ipo_series(a, master, cutoff, cfg)
                    if s is not None:
                        ipo[tk] = s
            except Exception as e:
                print(f"      WARNING: IPO-Reihe {tk} uebersprungen ({e})")
            # GLB: eigener try; veraltete/gehaltene Ticker (letzter Close nicht
            # am letzten Master-Tag) werden uebersprungen.
            try:
                if (glb_monthly is not None and tk in ipo_set and tk in glb_monthly
                        and a["c"] and a["c"][-1] is not None):
                    row = glb.analyze(glb_monthly[tk], master, a["h"], a["l"], a["c"], a["v"])
                    if row is not None:
                        ip2 = ip if ip is not None else [None, None]
                        glb_rows[tk] = {**row, "dvol50": ip2[0], "atr14": ip2[1]}
            except Exception as e:
                print(f"      WARNING: GLB {tk} uebersprungen ({e})")
            # Screener: eigener try; nur Ticker mit Close am letzten Master-Tag.
            try:
                if tk in scr_set and a["c"] and a["c"][-1] is not None:
                    m = screener_data.metrics(a["c"], a["h"], a["l"], a["v"],
                                              dates=master, bench=bars[bench]["c"], o=a.get("o"))
                    if m is not None:
                        scr_rows[tk] = m
            except Exception as e:
                print(f"      WARNING: Screener {tk} uebersprungen ({e})")

    broad_set = set(broad)
    # scr_set kann Ticker ausserhalb des Industry-Universums enthalten (Themen-ETFs).
    extra = sorted(scr_set - set(broad) - set(keep))
    order = [tk for tk in dict.fromkeys(list(keep) + list(broad) + extra + [etf_sym]) if tk != bench]
    chunks = [order[i:i + cfg["CHUNK"]] for i in range(0, len(order), cfg["CHUNK"])]
    for i, chunk in enumerate(chunks, 1):
        try:
            got = _download(chunk)
            _absorb(got)
            if i % 5 == 0 or i == len(chunks):
                print(f"      Block {i}/{len(chunks)}: {len(bars) - 1} Konstituenten, "
                      f"{len(universe)} RS-Universum")
        except Exception as e:
            print(f"      WARNING: leaders bar chunk {i} failed: {e}")

    # Nur Konstituenten einzeln nachholen - im breiten Universum sind
    # Ausfaelle (Delistings, Sonderfaelle) normal und kosten nur Laufzeit.
    missing = [tk for tk in keep if tk not in bars and tk != bench]
    if missing:
        before = len(bars)
        for tk in missing:
            try:
                _absorb(_download([tk]))
            except Exception as e:
                print(f"      WARNING: retry failed for {tk}: {e}")
        print(f"      Retry: {len(bars) - before}/{len(missing)} nachgeholt.")
    return (master, bars, universe, inplay, ipo, etf.get("a"),
            glb_rows if glb_monthly is not None else None, scr_rows)


def fetch_exchanges(tickers: list, known: dict, cfg: dict = LEADERS_CONFIG) -> dict:
    """{ticker: TV-Praefix|None}. Bekannte Zuordnungen aus dem Vorlauf werden
    wiederverwendet - Boersenwechsel sind selten, Einzelabfragen teuer."""
    import yfinance as yf

    out = {tk: known[tk] for tk in tickers if known.get(tk)}
    todo = [tk for tk in tickers if tk not in out]

    def _one(tk):
        try:
            return tk, tv_exchange(yf.Ticker(tk).fast_info["exchange"])
        except Exception:
            return tk, None

    with ThreadPoolExecutor(max_workers=cfg["EXCHANGE_WORKERS"]) as pool:
        for fut in as_completed([pool.submit(_one, tk) for tk in todo]):
            tk, ex = fut.result()
            out[tk] = ex
    return out


def fetch_earnings(tickers: list, prev: dict, today: str, cfg: dict = LEADERS_CONFIG) -> dict:
    """{ticker: naechstes Earnings-Datum 'YYYY-MM-DD' >= today | None}.
    Einmal pro Tag: lief der Abruf heute schon, werden die Werte aus dem
    Vorlauf uebernommen (prev = {ticker: datum}, nur gueltig bei gleichem Tag)."""
    import yfinance as yf

    out = {tk: prev[tk] for tk in tickers if tk in prev}
    todo = [tk for tk in tickers if tk not in out]

    def _one(tk):
        try:
            ds = yf.Ticker(tk).calendar.get("Earnings Date") or []
            fut = sorted(d.isoformat() for d in ds if d.isoformat() >= today)
            return tk, fut[0] if fut else None
        except Exception:
            return tk, None

    with ThreadPoolExecutor(max_workers=cfg["EARNINGS_WORKERS"]) as pool:
        for fut in as_completed([pool.submit(_one, tk) for tk in todo]):
            tk, d = fut.result()
            out[tk] = d
    return out


def compact_series(b: dict, cfg: dict = LEADERS_CONFIG) -> dict:
    """Kurze Feldnamen + Kappung: c/h ueber LONG_BARS, o/l/v ueber SHORT_BARS."""
    L, S = cfg["LONG_BARS"], cfg["SHORT_BARS"]
    return {
        "c": [_round_px(x) for x in b["c"][-L:]],
        "h": [_round_px(x) for x in b["h"][-L:]],
        "o": [_round_px(x) for x in b["o"][-S:]],
        "l": [_round_px(x) for x in b["l"][-S:]],
        "v": [None if x is None else int(x) for x in b["v"][-S:]],
    }


def _read_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  WARNING: {path.name} nicht lesbar ({e})")
        return None


def build_leaders(themes: dict, industries: dict | None = None, cfg: dict = LEADERS_CONFIG):
    """Kompletter Lauf -> (constituents_payload, bars_payload).

    industries: data.json-Industries mit "tickers" - das breite RS-Universum.
    Fehlt es, faellt das RS-Universum auf die Theme-Mitglieder zurueck (und
    die Datei sagt das in rs_universe.source).
    """
    prev_const = _read_json(CONSTITUENTS_PATH) or {}
    prev_bars = _read_json(BARS_PATH) or {}
    overrides = prev_const.get("overrides") or {}
    known_ex = {tk: row.get("x") for tk, row in (prev_bars.get("tickers") or {}).items()}

    keep = []
    seen = set()
    for row in themes.values():
        for tk in row.get("tickers") or []:
            if tk not in seen:
                seen.add(tk)
                keep.append(tk)
    for ov in overrides.values():
        for s in ov.get("tickers") or []:
            tk = s.split(":")[-1]
            if tk not in seen:
                seen.add(tk)
                keep.append(tk)

    broad = list(dict.fromkeys(
        tk for row in (industries or {}).values() for tk in (row.get("tickers") or [])))
    rs_source = "finviz_industries"
    if not broad:
        broad, rs_source = list(keep), "theme_members"
    print(f"    Leading Stocks: {len(keep)} Theme-Mitglieder + RS-Universum "
          f"{len(broad)} Ticker ({rs_source}), lade {cfg['PERIOD']} Kursdaten…")

    excluded = {tk for name in cfg["IPO_EXCLUDE_INDUSTRIES"]
                for tk in ((industries or {}).get(name) or {}).get("tickers") or []}
    ipo_set = {tk for tk in broad if tk not in excluded} if industries else set()
    # Monatsabruf erst nach SPY (siehe fetch_bars_and_universe).
    glb_fetch = (lambda: fetch_monthly(sorted(ipo_set), cfg)) if ipo_set else None
    theme_etf_tk = [e["ticker"] for e in THEMATIC_ETFS]
    master, bars, universe, inplay, ipo, etf, glb_rows, scr_rows = fetch_bars_and_universe(
        keep, broad, cfg, ipo_set=ipo_set, glb_fetch=glb_fetch,
        scr_set=ipo_set | set(theme_etf_tk))
    # Themen-ETFs aus dem Aktien-Screener herausnehmen -> eigene Datei.
    theme_etf_rows = {t: scr_rows.pop(t) for t in theme_etf_tk if t in scr_rows}
    print(f"    Kursdaten: {len(bars) - 1}/{len(keep)} Konstituenten, "
          f"RS-Universum {len(universe)}/{len(broad)} mit vollstaendiger Historie, "
          f"In-Play-Universum {len(inplay)}, IPO-Neulinge {len(ipo)}.")

    const = select_constituents(themes, overrides, cfg)
    picked = sorted({tk for c in const.values() for tk in c["tickers"]})
    exchanges = fetch_exchanges([tk for tk in picked if tk in bars], known_ex, cfg)
    counts = membership_counts(themes)
    print(f"    Konstituenten: {len(picked)} eindeutige Ticker, "
          f"Boerse bekannt fuer {sum(1 for v in exchanges.values() if v)}.")

    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    prev_earn = ({tk: row.get("e") for tk, row in (prev_bars.get("tickers") or {}).items()}
                 if prev_bars.get("earnings_date") == today else {})
    earnings = fetch_earnings([tk for tk in picked if tk in bars], prev_earn, today, cfg)
    print(f"    Earnings: {sum(1 for v in earnings.values() if v)} Termine bekannt.")

    const_out = {
        "schema_version": SCHEMA_VERSION,
        "date": today,
        "generated_at": now.isoformat(),
        "selection": {
            "rule": "alle Finviz-Theme-Mitglieder 1:1 (inkl. Mehrfach-Zuordnungen)",
            "min": cfg["MIN_CONSTITUENTS"],
        },
        "themes": {
            name: {
                "source": c["source"],
                "members_total": c["members_total"],
                "thin": c["thin"],
                "tickers": [tv_symbol(tk, exchanges.get(tk)) for tk in c["tickers"]],
            }
            for name, c in const.items()
        },
        # Anzahl Themes je Ticker laut Finviz (1 = exklusiv)
        "memberships": {tv_symbol(tk, exchanges.get(tk)): counts.get(tk, 0) for tk in picked},
        "overrides": overrides,
    }

    L = cfg["LONG_BARS"]
    bars_out = {
        "schema_version": SCHEMA_VERSION,
        "date": today,
        "fetched_at": now.isoformat(),
        "earnings_date": today,
        "benchmark": cfg["BENCHMARK"],
        "long_bars": L,
        "short_bars": cfg["SHORT_BARS"],
        "dates": master[-L:],
        "bench": compact_series(bars[cfg["BENCHMARK"]], cfg),
        "tickers": {
            tk: {"x": exchanges.get(tk), "e": earnings.get(tk), **compact_series(bars[tk], cfg)}
            for tk in picked if tk in bars
        },
        "rs_universe": {
            "source": rs_source,
            "fields": [f"roc{n}" for n in cfg["RS_ROCS"]] + [f"dvol{cfg['RS_DVOL_BARS']}"],
            "min_price": cfg["RS_MIN_PRICE"],
            "rows": universe,
        },
        "inplay_universe": {
            "fields": [f"dvol{cfg['INPLAY_DVOL_BARS']}", f"atr{cfg['INPLAY_ATR_BARS']}"],
            "min_bars": cfg["INPLAY_MIN_BARS"],
            "rows": inplay,
        },
    }
    cutoff = ipo_cutoff(master, cfg)
    k0 = next(i for i, d in enumerate(master) if d >= cutoff)
    ipo_out = {
        "schema_version": 1,
        "date": today,
        "window_days": cfg["IPO_WINDOW_DAYS"],
        "excluded_industries": cfg["IPO_EXCLUDE_INDUSTRIES"],
        "dates": master[k0:],
        "bench": {"c": [_round_px(x) for x in bars[cfg["BENCHMARK"]]["c"][k0:]]},
        "etf": ({"symbol": cfg["IPO_ETF"], "c": [_round_px(x) for x in etf["c"][k0:]]}
                if etf else None),
        "tickers": ipo,
    }
    glb_out = None
    if glb_rows is not None and industries:
        glb_out = {
            "schema_version": 1,
            "date": today,
            "data_date": master[-1],
            "source": GLB_SOURCE,
            "cfg": glb.GLB_CFG,
            "rows": glb_rows,
        }
    # Screener "AS Rating": Market Cap aus dem Wochen-Cache der Aktienanzahl.
    # Eigener try: Fehler hier kosten nur screener.json / den Cache.
    scr_out, shares_cache, bs_out = None, None, None
    try:
        if industries and scr_rows:
            shares_cache = screener_data.fetch_shares(
                sorted(scr_rows), _read_json(SHARES_PATH), today)
            industry_of = {tk: name for name, row in industries.items()
                           for tk in (row.get("tickers") or [])}
            scr_out = screener_data.build_out(
                scr_rows, (shares_cache or {}).get("shares") or {}, industry_of, master[-1], today)
            print(f"    Screener: {len(scr_rows)} Aktien, Market Cap fuer "
                  f"{sum(1 for r in scr_out['rows'].values() if r[-2])}.")
            bs_out = screener_data.build_bs_out(scr_rows, industry_of, master[-1], today)
            print(f"    Bull Snorts ({bs_out['days']} T): {len(bs_out['events'])} Ereignisse.")
    except Exception as e:
        print(f"    WARNING: Screener nicht erstellt ({e})")
    etf_out = None
    try:
        etf_out = screener_data.build_etf_out(theme_etf_rows, THEMATIC_ETFS, master[-1], today)
        print(f"    Themen-ETFs: {len(etf_out['rows'])} aktiv, {len(etf_out['hidden'])} ausgeblendet.")
    except Exception as e:
        print(f"    WARNING: Themen-ETFs nicht erstellt ({e})")
    return const_out, bars_out, ipo_out, glb_out, scr_out, shares_cache, etf_out, bs_out


def write_leaders(themes: dict, industries: dict | None = None, cfg: dict = LEADERS_CONFIG) -> dict:
    const_out, bars_out, ipo_out, glb_out, scr_out, shares_cache, etf_out, bs_out = build_leaders(themes, industries, cfg)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONSTITUENTS_PATH.write_text(
        json.dumps(const_out, ensure_ascii=False, indent=1), encoding="utf-8")
    BARS_PATH.write_text(
        json.dumps(bars_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # IPO-Datei zuletzt und isoliert: ein Fehler hier kostet nie die Leader-Dateien.
    try:
        IPO_PATH.write_text(
            json.dumps(ipo_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"    Saved ipo_bars.json ({len(ipo_out['tickers'])} Neulinge, "
              f"ETF {'ja' if ipo_out['etf'] else 'nein'})")
    except Exception as e:
        print(f"    WARNING: ipo_bars.json nicht geschrieben ({e}) — alte Datei bleibt.")
    # GLB zuletzt und isoliert; None -> nichts schreiben (alte Datei bleibt).
    if glb_out is not None:
        try:
            GLB_PATH.write_text(
                json.dumps(glb_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"    Saved glb.json ({len(glb_out['rows'])} Zeilen)")
        except Exception as e:
            print(f"    WARNING: glb.json nicht geschrieben ({e}) — alte Datei bleibt.")
    # Screener + Aktienanzahl-Cache zuletzt und isoliert.
    for path, payload, label in ((SHARES_PATH, shares_cache, "shares_cache.json"),
                                 (SCREENER_PATH, scr_out, "screener.json"),
                                 (THEME_ETF_PATH, etf_out, "theme_etfs.json"),
                                 (BULL_SNORT_PATH, bs_out, "bull_snorts.json")):
        if payload is None:
            continue
        try:
            path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"    Saved {label}")
        except Exception as e:
            print(f"    WARNING: {label} nicht geschrieben ({e}) — alte Datei bleibt.")
    return bars_out


def write_theme_etfs(themes: dict, cfg: dict = LEADERS_CONFIG) -> dict | None:
    """Oeffentliche Seite: nur docs/data/theme_etfs.json schreiben.

    Einzelaktien-Dateien (Leaders, IPO, GLB, Screener, Bull Snorts) liegen nur noch
    im privaten Repo trading-desk. Ohne Industries entfaellt auch der breite
    RS-Download und der Aktienanzahl-Cache. None -> alte Datei bleibt.
    """
    etf_out = build_leaders(themes, None, cfg)[6]
    if etf_out is None:
        return None
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    THEME_ETF_PATH.write_text(json.dumps(etf_out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("    Saved theme_etfs.json")
    return etf_out


def load_existing_theme_etfs() -> dict | None:
    return _read_json(THEME_ETF_PATH)


def load_existing_bars() -> dict | None:
    return _read_json(BARS_PATH)
