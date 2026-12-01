import unittest
from datetime import date, timedelta

import theme_etfs as te


def _dates(n):
    d, out = date(2024, 1, 1), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


class TestMetrics(unittest.TestCase):
    def setUp(self):
        self.d = _dates(300)

    def _bars(self, c, v=1_000_000):
        return {"dates": self.d, "c": c, "h": [x and x * 1.01 for x in c], "l": [x and x * 0.99 for x in c], "v": [v] * len(c)}

    def test_perf_dvol_atr_dh(self):
        c = [100.0 + i for i in range(300)]
        m = te.metrics(self._bars(c))
        last = c[-1]
        self.assertAlmostEqual(m["p1w"], round((last / c[-6] - 1) * 100, 2))
        self.assertAlmostEqual(m["p1m"], round((last / c[-22] - 1) * 100, 2))
        self.assertAlmostEqual(m["p3m"], round((last / c[-64] - 1) * 100, 2))
        self.assertAlmostEqual(m["p6m"], round((last / c[-127] - 1) * 100, 2))
        self.assertEqual(m["dv20"], round(sum(c[-20:]) / 20 * 1_000_000))
        self.assertAlmostEqual(m["dh"], round((last / (c[-1] * 1.01) - 1) * 100, 2))
        self.assertGreater(m["atr"], 0)
        self.assertEqual(m["nb"], 300)

    def test_stage_up_and_down(self):
        up = te.metrics(self._bars([50.0 * 1.004 ** i for i in range(300)]))
        self.assertTrue(up["stage"].startswith("2"))
        down = te.metrics(self._bars([200.0 * 0.996 ** i for i in range(300)]))
        self.assertEqual(down["stage"], "4")

    def test_no_last_close(self):
        # Benchmark hat schon heute, ETF noch nicht -> Vortag zaehlt.
        m = te.metrics(self._bars([10.0] * 298 + [11.0, None]))
        self.assertEqual(m["px"], 11.0)
        # Laenger kein Kurs -> ausblenden.
        self.assertIsNone(te.metrics(self._bars([10.0] * 296 + [None] * 4)))


class TestBuildOut(unittest.TestCase):
    def test_hidden_reasons_and_schema(self):
        uni = [{"ticker": "A", "name": "Alpha", "theme": "T1", "priority": 1},
               {"ticker": "B", "name": "Beta", "theme": "T1", "priority": 2},
               {"ticker": "C", "name": "Gamma", "theme": "T2", "priority": 1}]
        rows = {"A": {"dv20": 5e6, "p1w": 1.0}, "B": {"dv20": 5e5}}
        out = te.build_out(rows, uni, "2026-11-27", "2026-11-30")
        self.assertEqual(out["date"], "2026-11-30")
        self.assertEqual(out["data_date"], "2026-11-27")
        self.assertEqual(out["fields"][-3:], ["name", "theme", "prio"])
        self.assertEqual(list(out["rows"]), ["A"])
        self.assertEqual(out["rows"]["A"][-3:], ["Alpha", "T1", 1])
        self.assertEqual({h["t"]: h["reason"] for h in out["hidden"]}, {"B": "illiquide", "C": "kein Kurs"})


class TestWrite(unittest.TestCase):
    def test_none_keeps_old_file(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "theme_etfs.json"
            path.write_text("alt")
            with mock.patch.object(te, "build", return_value=None), mock.patch.object(te, "PATH", path):
                self.assertIsNone(te.write())
            self.assertEqual(path.read_text(), "alt")

    def test_writes_payload(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data" / "theme_etfs.json"
            payload = {"date": "2026-11-30", "rows": {}}
            with mock.patch.object(te, "build", return_value=payload), mock.patch.object(te, "PATH", path):
                self.assertEqual(te.write(), payload)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), payload)


if __name__ == "__main__":
    unittest.main()
