import unittest

import screener_data as sd


def ramp(n, start=100.0, step=1.0):
    c = [start + step * i for i in range(n)]
    h = [x * 1.02 for x in c]
    l = [x * 0.98 for x in c]
    v = [1_000_000] * n
    return c, h, l, v


class TestMetrics(unittest.TestCase):
    def test_full_history(self):
        c, h, l, v = ramp(300)
        m = sd.metrics(c, h, l, v)
        last = c[-1]
        self.assertEqual(m["px"], round(last, 2))
        self.assertAlmostEqual(m["p1w"], round((last / c[-6] - 1) * 100, 2))
        self.assertAlmostEqual(m["p12m"], round((last / c[-253] - 1) * 100, 2))
        self.assertEqual(m["dv20"], round(sum(a * b for a, b in zip(c[-20:], v[-20:])) / 20))
        sma200 = sum(c[-200:]) / 200
        self.assertAlmostEqual(m["d200"], round((last / sma200 - 1) * 100, 2))
        prev = sum(c[-220:-20]) / 200
        self.assertAlmostEqual(m["s200"], round((sma200 / prev - 1) * 100, 2))
        self.assertAlmostEqual(m["adr"], round((1.02 / 0.98 - 1) * 100, 2))
        self.assertGreater(m["atr"], 0)
        self.assertAlmostEqual(m["dh"], round((last / max(h[-252:]) - 1) * 100, 2))

    def test_short_history_partial_none(self):
        c, h, l, v = ramp(60)
        m = sd.metrics(c, h, l, v)
        self.assertIsNotNone(m["p1m"])
        self.assertIsNone(m["p6m"])
        self.assertIsNone(m["d200"])
        self.assertIsNone(m["s200"])
        self.assertIsNotNone(m["d50"])

    def test_gap_in_window_gives_none_for_that_field(self):
        c, h, l, v = ramp(300)
        c[-3] = None
        m = sd.metrics(c, h, l, v)
        self.assertIsNone(m["dv20"])
        self.assertIsNotNone(m["p12m"])   # nur Endpunkte zählen

    def test_last_close_missing_is_none(self):
        c, h, l, v = ramp(50)
        c[-1] = None
        self.assertIsNone(sd.metrics(c, h, l, v))


class TestSinceIpo(unittest.TestCase):
    def test_young_stock_uses_available_bars(self):
        n = 6
        c = [None] * 100 + [100.0 + i for i in range(n)]
        h = [None] * 100 + [x * 1.02 for x in c[100:]]
        l = [None] * 100 + [x * 0.98 for x in c[100:]]
        v = [None] * 100 + [1_000_000] * n
        m = sd.metrics(c, h, l, v)
        self.assertEqual(m["nb"], 6)
        self.assertEqual(m["dv20"], round(sum(a * b for a, b in zip(c[100:], v[100:])) / 6))
        self.assertAlmostEqual(m["adr"], round((1.02 / 0.98 - 1) * 100, 2))
        self.assertIsNotNone(m["atr"])
        self.assertIsNone(m["d200"])        # SMA/Steigung/AS bleiben leer -> per Filter-Ausnahme
        self.assertIsNone(m["s200"])
        self.assertIsNone(m["p1m"])

    def test_too_young_stays_none(self):
        c = [None] * 100 + [10.0, 11.0, 12.0]
        h = [None] * 100 + [11.0, 12.0, 13.0]
        l = [None] * 100 + [9.0, 10.0, 11.0]
        v = [None] * 100 + [5, 5, 5]
        m = sd.metrics(c, h, l, v)
        self.assertEqual(m["nb"], 3)
        self.assertIsNone(m["dv20"])
        self.assertIsNone(m["adr"])

    def test_old_stock_with_gap_stays_none(self):
        c, h, l, v = ramp(300)
        c[-3] = None
        self.assertIsNone(sd.metrics(c, h, l, v)["dv20"])


class TestShares(unittest.TestCase):
    def test_fresh_cache_is_reused(self):
        prev = {"date": "2026-11-25", "shares": {"A": 10}}
        calls = []
        out = sd.fetch_shares(["A"], prev, "2026-11-28", fetcher=lambda tk: calls.append(tk) or 5)
        self.assertEqual(out, prev)
        self.assertEqual(calls, [])

    def test_fresh_cache_tops_up_missing_only(self):
        prev = {"date": "2026-11-25", "shares": {"A": 10}}
        calls = []
        out = sd.fetch_shares(["A", "B"], prev, "2026-11-28",
                              fetcher=lambda tk: calls.append(tk) or 5, cfg={**sd.SCREEN_CFG, "SHARES_RETRY_SLEEP": 0})
        self.assertEqual(calls, ["B"])
        self.assertEqual(out, {"date": "2026-11-25", "shares": {"A": 10, "B": 5}})

    def test_failed_tickers_get_a_second_pass(self):
        seen = {}
        def f(tk):
            seen[tk] = seen.get(tk, 0) + 1
            if seen[tk] == 1:
                raise RuntimeError("Too Many Requests")
            return 9
        out = sd.fetch_shares(["A", "B"], None, "2026-11-28", fetcher=f,
                              cfg={**sd.SCREEN_CFG, "SHARES_RETRY_SLEEP": 0})
        self.assertEqual(out["shares"], {"A": 9, "B": 9})

    def test_stale_cache_refetches_and_keeps_old_on_failure(self):
        prev = {"date": "2026-11-01", "shares": {"A": 10, "B": 20}}
        def f(tk):
            if tk == "B":
                raise RuntimeError("boom")
            return {"A": 11, "C": 30}.get(tk)
        out = sd.fetch_shares(["A", "B", "C"], prev, "2026-11-28", fetcher=f,
                              cfg={**sd.SCREEN_CFG, "SHARES_RETRY_SLEEP": 0})
        self.assertEqual(out["date"], "2026-11-28")
        self.assertEqual(out["shares"], {"A": 11, "B": 20, "C": 30})

    def test_low_coverage_keeps_previous_cache(self):
        prev = {"date": "2026-11-01", "shares": {"A": 10}}
        out = sd.fetch_shares(["A", "B", "C", "D"], prev, "2026-11-28", fetcher=lambda tk: None,
                              cfg={**sd.SCREEN_CFG, "SHARES_RETRY_SLEEP": 0})
        self.assertEqual(out, prev)

    def test_no_prev(self):
        out = sd.fetch_shares(["A"], None, "2026-11-28", fetcher=lambda tk: 7)
        self.assertEqual(out, {"date": "2026-11-28", "shares": {"A": 7}})


class TestBuildOut(unittest.TestCase):
    def test_rows_as_arrays_with_mcap_and_industry(self):
        rows = {"A": {k: None for k in sd.FIELDS} | {"px": 10.0}}
        out = sd.build_out(rows, {"A": 1_000}, {"A": "Gold"}, "2026-11-27", "2026-11-28")
        self.assertEqual(out["fields"][-2:], ["mcap", "ind"])
        row = out["rows"]["A"]
        self.assertEqual(row[out["fields"].index("px")], 10.0)
        self.assertEqual(row[-2], 10_000)
        self.assertEqual(row[-1], "Gold")
        self.assertEqual(out["data_date"], "2026-11-27")




def bdays(n, start="2024-12-02"):
    """n Handelstage Mo–Fr ab einem Montag (ohne Feiertage)."""
    import datetime as dt
    d, out = dt.date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def weekly_path(weekly_closes, dates):
    """Tagesschlüsse: jeder Tag einer Woche = Wochenwert (Freitag = Wochenschluss)."""
    import datetime as dt
    keys, c = [], []
    for d in dates:
        k = dt.date.fromisoformat(d).isocalendar()[:2]
        if not keys or keys[-1] != k:
            keys.append(k)
        c.append(weekly_closes[min(len(keys) - 1, len(weekly_closes) - 1)])
    return c


class TestWeinstein(unittest.TestCase):
    def setUp(self):
        self.dates = bdays(100 * 5)          # 100 Wochen, endet an einem Freitag

    def _m(self, wk):
        c = weekly_path(wk, self.dates)
        h = [x * 1.01 for x in c]
        l = [x * 0.99 for x in c]
        v = [1_000_000] * len(c)
        spy = weekly_path([100.0] * 100, self.dates)
        return sd.metrics(c, h, l, v, dates=self.dates, bench=spy)

    def test_early_stage2_after_base(self):
        # 88 Wochen Basis bei 50, dann 12 Wochen Anstieg auf 56 (SMA 30W dreht frisch)
        wk = [50.0] * 88 + [50.0 + 0.5 * i for i in range(1, 13)]
        m = self._m(wk)
        self.assertGreater(m["w30"], 0)
        self.assertLessEqual(m["w30"], 15)
        self.assertGreater(m["w30s"], 0)
        self.assertLessEqual(m["w30t"], 13)
        self.assertGreater(m["mrs"], 0)
        self.assertEqual(m["stage"], "2 früh")

    def test_late_stage2(self):
        wk = [20.0 + 1.0 * i for i in range(100)]      # läuft seit 100 Wochen
        m = self._m(wk)
        self.assertEqual(m["stage"], "2 spät")
        self.assertGreater(m["w30t"], 13)

    def test_stage4(self):
        wk = [200.0 - 1.0 * i for i in range(100)]
        self.assertEqual(self._m(wk)["stage"], "4")

    def test_stage1_flat(self):
        wk = [50.0 + (0.3 if i % 2 else -0.3) for i in range(100)]
        self.assertEqual(self._m(wk)["stage"], "1")

    def test_ma_values_relative_to_price(self):
        wk = [20.0 + 1.0 * i for i in range(100)]
        m = self._m(wk)
        # Aufwärtstrend: kurze MAs näher am Kurs als lange -> m_s20 > m_s200 (weniger negativ)
        self.assertLess(m["m_s200"], m["m_s20"])
        self.assertLess(m["m_e50"], m["m_e10"])
        self.assertLess(m["m_w30"], m["m_w10"])
        for k in ("m_e8", "m_e10", "m_e20", "m_e21", "m_e50", "m_s10", "m_s20", "m_s50", "m_s150", "m_s200", "m_w10", "m_w30", "m_w40"):
            self.assertIn(k, m)

    def test_short_history_none(self):
        dates = self.dates[-30:]
        c = [10.0 + i for i in range(30)]
        m = sd.metrics(c, c, c, [1] * 30, dates=dates, bench=[100.0] * 30)
        self.assertIsNone(m["w30"])
        self.assertIsNone(m["stage"])
        self.assertIsNone(m["m_s200"])
        self.assertIsNotNone(m["m_s20"])




class TestThemeEtfOut(unittest.TestCase):
    def test_active_and_hidden(self):
        universe = [
            {"ticker": "CIBR", "name": "First Trust Cyber", "theme": "Cybersecurity", "priority": 1},
            {"ticker": "BUG", "name": "Global X Cyber", "theme": "Cybersecurity", "priority": 2},
            {"ticker": "DEAD", "name": "Closed ETF", "theme": "Nuclear", "priority": 3},
            {"ticker": "TINY", "name": "Tiny ETF", "theme": "Nuclear", "priority": 3},
        ]
        base = {k: None for k in sd.FIELDS}
        rows = {"CIBR": {**base, "px": 70.0, "dv20": 50e6}, "BUG": {**base, "px": 30.0, "dv20": 5e6},
                "TINY": {**base, "px": 10.0, "dv20": 0.2e6}}
        out = sd.build_etf_out(rows, universe, "2026-11-27", "2026-11-28")
        self.assertEqual(out["fields"][-3:], ["name", "theme", "prio"])
        self.assertEqual(sorted(out["rows"]), ["BUG", "CIBR"])
        self.assertEqual(out["rows"]["CIBR"][-3:], ["First Trust Cyber", "Cybersecurity", 1])
        self.assertEqual(out["hidden"], [{"t": "DEAD", "theme": "Nuclear", "reason": "kein Kurs"},
                                         {"t": "TINY", "theme": "Nuclear", "reason": "illiquide"}])
        self.assertEqual(out["data_date"], "2026-11-27")




class TestBullSnort(unittest.TestCase):
    def _series(self, n=60):
        c = [20.0] * n
        h = [20.4] * n
        l = [19.6] * n
        v = [1_000_000] * n
        return c, h, l, v

    def _snort(self, c, h, l, v, i, close=21.0, high=21.2, low=20.0, vol=4_000_000):
        c[i], h[i], l[i], v[i] = close, high, low, vol

    def test_day_values(self):
        c, h, l, v = self._series()
        self._snort(c, h, l, v, -1)
        m = sd.metrics(c, h, l, v)
        self.assertAlmostEqual(m["chg1d"], 5.0)
        self.assertAlmostEqual(m["rv20"], 4.0)
        self.assertEqual(m["dvd"], 84_000_000)
        self.assertAlmostEqual(m["dcr"], round(100 * (21.0 - 20.0) / (21.2 - 20.0), 1))

    def test_snort_today_and_history_window(self):
        c, h, l, v = self._series(60)
        dates = bdays(60)
        self._snort(c, h, l, v, -1)                 # heute
        self._snort(c, h, l, v, -15)                # vor 14 Handelstagen (im 20er-Fenster)
        c[-14] = 21.0                               # Folgetag bleibt oben (kein neuer Snort)
        self._snort(c, h, l, v, -30)                # außerhalb des Fensters
        ev = sd.bull_snorts(dates, c, h, l, v)
        self.assertEqual([e["date"] for e in ev], [dates[59], dates[45]])
        self.assertAlmostEqual(ev[0]["rv"], round(4.0 / 1.15, 2))   # älterer Snort liegt in den 20 Vortagen
        m = sd.metrics(c, h, l, v, dates=dates)
        self.assertEqual(m["bs_last"], 0)
        self.assertEqual(m["bs_n"], 2)

    def test_each_rule_just_missed(self):
        base = dict(close=21.0, high=21.2, low=20.0, vol=4_000_000)
        cases = {
            "RV 2.99": dict(base, vol=2_990_000),
            "Chg 3%": dict(base, close=20.6, high=20.7, low=20.0),       # genau +3 %, nicht > 3
            "DCR 50%": dict(base, close=20.6, high=21.2, low=20.0),      # DCR 50 % und Chg 3 %
            "Last 5$": None,
            "$-Vol 20M": dict(base, vol=900_000),                         # auch RV fällt, egal
        }
        for name, kw in cases.items():
            c, h, l, v = self._series()
            if kw is None:            # Kurs unter 5 $
                c, h, l = [4.0] * 60, [4.1] * 60, [3.9] * 60
                c[-1], h[-1], l[-1], v[-1] = 4.3, 4.35, 4.0, 4_000_000
            else:
                self._snort(c, h, l, v, -1, **kw)
            self.assertEqual(sd.bull_snorts([f"d{i}" for i in range(60)], c, h, l, v), [], name)

    def test_gap_in_prior_volume_skips_day(self):
        c, h, l, v = self._series()
        self._snort(c, h, l, v, -1)
        v[-5] = None
        self.assertEqual(sd.bull_snorts([f"d{i}" for i in range(60)], c, h, l, v), [])


class TestBullSnortOut(unittest.TestCase):
    def test_events_sorted_with_industry(self):
        rows = {
            "AAA": {"px": 30.0, "_bs": [{"date": "2026-11-20", "i": 5, "close": 25.0, "chg": 5.0, "rv": 4.0, "dvd": 1, "dcr": 80.0, "low": 24.0}]},
            "BBB": {"px": 12.0, "_bs": [{"date": "2026-11-27", "i": 9, "close": 11.0, "chg": 4.0, "rv": 3.5, "dvd": 1, "dcr": 70.0, "low": 10.5},
                                         {"date": "2026-11-20", "i": 5, "close": 9.0, "chg": 6.0, "rv": 6.0, "dvd": 1, "dcr": 90.0, "low": 8.5}]},
            "CCC": {"px": 5.0, "_bs": []},
        }
        out = sd.build_bs_out(rows, {"AAA": "Gold"}, "2026-11-27", "2026-11-28")
        self.assertEqual([(e["t"], e["date"]) for e in out["events"]],
                         [("BBB", "2026-11-27"), ("BBB", "2026-11-20"), ("AAA", "2026-11-20")])
        self.assertEqual(out["events"][2]["ind"], "Gold")
        self.assertEqual(out["events"][2]["px"], 30.0)
        self.assertNotIn("i", out["events"][0])
        self.assertEqual(out["days"], 20)


if __name__ == "__main__":
    unittest.main()


class TestCandles(unittest.TestCase):
    cfg = sd.SCREEN_CFG

    def test_inside_day_and_range(self):
        m = sd.candle_values([10, 10.5], [10, 10.6], [12, 11], [8, 10], 5.0)
        self.assertEqual(m["ins"], 1)
        self.assertAlmostEqual(m["rngadr"], round(10 / 5.0, 2))
        self.assertEqual(sd.candle_values([10, 10], [10, 10], [12, 13], [8, 9], 5.0)["ins"], 0)

    def test_hammer_and_doji(self):
        # Koerper 0,5, unterer Schatten 3 -> 6
        self.assertEqual(sd.candle_values([None, 10], [None, 10.5], [None, 10.6], [None, 7], 5.0)["lsr"], 6.0)
        # Doji: Koerper 0 -> Deckel
        self.assertEqual(sd.candle_values([None, 10], [None, 10], [None, 10], [None, 7], 5.0)["lsr"], 99.0)

    def test_gap_down_reversal(self):
        # Vortag rot 12 -> 10, heute Eroeffnung 9, Schluss 10.5 -> GDR
        self.assertEqual(sd.candle_values([12, 9], [10, 10.5], [12.2, 10.8], [9.8, 8.9], 5.0)["gdr"], 1)
        # Meeting Lines: Schluss knapp unter Vortagesschluss (Toleranz 0,2 %)
        self.assertEqual(sd.candle_values([12, 9], [10, 9.99], [12.2, 10], [9.8, 8.9], 5.0)["gdr"], 1)
        # kein Gap: Eroeffnung ueber Vortagesschluss
        self.assertEqual(sd.candle_values([12, 10.2], [10, 10.5], [12.2, 10.8], [9.8, 10], 5.0)["gdr"], 0)
        # Vortag gruen
        self.assertEqual(sd.candle_values([9, 9], [10, 10.5], [10.2, 10.8], [8.8, 8.9], 5.0)["gdr"], 0)

    def test_without_open(self):
        m = sd.candle_values(None, [10, 10.5], [12, 11], [8, 10], 5.0)
        self.assertIsNone(m["lsr"])
        self.assertIsNone(m["gdr"])
        self.assertEqual(m["ins"], 1)

    def test_metrics_includes_candles(self):
        c, h, l, v = ramp(300)
        m = sd.metrics(c, h, l, v, o=list(c))
        for k in ("ins", "rngadr", "lsr", "gdr", "m_e65"):
            self.assertIn(k, m)


class TestPinbar(unittest.TestCase):
    def series(self):
        # 40 Bars Aufwaertstrend, dann Pinbar: tiefes Tief (Swipe), Schluss oben, kleiner Koerper
        c = [100 + i for i in range(40)]
        h = [x + 1 for x in c]
        l = [x - 1 for x in c]
        o = list(c)
        # letzter Bar: Tief 128 unter allen 6 Vortiefs (132..137), Hoch 141, Schluss 140.5, Open 140
        c[-1], h[-1], l[-1], o[-1] = 135.5, 136.0, 128.0, 135.0
        h[-5] = 150.0       # Platz nach oben >= 1R (R = 7,5)
        return o, c, h, l

    def test_pin(self):
        o, c, h, l = self.series()
        m = sd.pin_values(o[-1], c, h, l)
        self.assertEqual(m["pin"], 1)
        self.assertAlmostEqual(m["stp"], round(7.5 / 135.5 * 100, 2))

    def test_no_headroom(self):
        o, c, h, l = self.series()
        h[-5] = 138.0
        self.assertEqual(sd.pin_values(o[-1], c, h, l)["pin"], 0)

    def test_big_body(self):
        o, c, h, l = self.series()
        self.assertEqual(sd.pin_values(130.0, c, h, l)["pin"], 0)
