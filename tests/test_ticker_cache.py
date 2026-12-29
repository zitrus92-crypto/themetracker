"""Finviz sperrt manche Actions-Runner komplett (403 auf alle Screener-Abrufe).
Dann duerfen gute Tickerlisten nicht durch leere ersetzt werden — sonst sind im
Frontend alle Checkboxen gesperrt und die ★-Buttons ohne Wirkung."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scraper
import ticker_cache


class TickerCacheTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "data" / "ticker_lists.json"

    def test_empty_lists_are_filled_from_last_good_state(self):
        ticker_cache.apply({"industries": {"A": {"tickers": ["X", "Y"]}}}, self.path)
        rows = {"A": {"tickers": []}, "B": {"tickers": []}}
        ticker_cache.apply({"industries": rows}, self.path)
        self.assertEqual(rows["A"]["tickers"], ["X", "Y"])
        self.assertEqual(rows["B"]["tickers"], [])

    def test_fresh_lists_win_and_update_the_cache(self):
        ticker_cache.apply({"themes": {"T": {"tickers": ["OLD"]}}}, self.path)
        rows = {"T": {"tickers": ["NEW"]}}
        ticker_cache.apply({"themes": rows}, self.path)
        self.assertEqual(rows["T"]["tickers"], ["NEW"])
        self.assertEqual(json.loads(self.path.read_text())["themes"]["T"], ["NEW"])

    def test_missing_group_keeps_its_cache(self):
        ticker_cache.apply({"themes": {"T": {"tickers": ["X"]}}}, self.path)
        ticker_cache.apply({"industries": {"A": {"tickers": ["Y"]}}}, self.path)
        self.assertEqual(json.loads(self.path.read_text())["themes"], {"T": ["X"]})

    def test_corrupt_cache_does_not_break_the_run(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{kaputt")
        rows = {"A": {"tickers": ["X"]}}
        ticker_cache.apply({"industries": rows}, self.path)
        self.assertEqual(rows["A"]["tickers"], ["X"])


class BlockedRunnerTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(scraper, "_consecutive_403", 0)
        p.start()
        self.addCleanup(p.stop)
        s = mock.patch.object(scraper.time, "sleep")
        s.start()
        self.addCleanup(s.stop)

    def _resp(self, status, text=""):
        r = scraper.requests.Response()
        r.status_code, r._content = status, text.encode()
        return r

    def test_stops_requesting_after_persistent_403(self):
        with mock.patch.object(scraper.requests, "get", side_effect=lambda *a, **k: self._resp(403)) as get:
            for i in range(100):
                self.assertEqual(scraper._fetch_tickers_for_slug(f"s{i}"), [])
        self.assertEqual(get.call_count, scraper.MAX_CONSECUTIVE_403)

    def test_success_resets_the_counter(self):
        seq = [self._resp(403), self._resp(200, 'data-ticker="NVDA"')]
        with mock.patch.object(scraper.requests, "get", side_effect=seq):
            self.assertEqual(scraper._fetch_tickers_for_slug("x"), ["NVDA"])
        self.assertEqual(scraper._consecutive_403, 0)


if __name__ == "__main__":
    unittest.main()
