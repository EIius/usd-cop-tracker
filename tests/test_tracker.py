import unittest
import tempfile
import shutil
from pathlib import Path
from app.rates.tracker import RateTracker
from app import config

class TestRateTracker(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.state_file = Path(self.test_dir) / "state.json"
        self.history_file = Path(self.test_dir) / "history.jsonl"
        self.tracker = RateTracker(state_file=self.state_file, history_file=self.history_file)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_initial_run(self):
        should_notify, details = self.tracker.update_and_check(4000.0)
        self.assertFalse(should_notify)
        self.assertEqual(details["reason"], "initial_baseline")
        self.assertEqual(self.tracker.state["last_notified_rate"], 4000.0)

    def test_small_change_no_notification(self):
        self.tracker.update_and_check(4000.0)
        # 0.1% change (4004.0) should not notify under 0.5% threshold
        should_notify, details = self.tracker.update_and_check(4004.0)
        self.assertFalse(should_notify)
        self.assertAlmostEqual(details["change_pct"], 0.1, places=2)

    def test_significant_increase(self):
        self.tracker.update_and_check(4000.0)
        # 4050.0 is a 1.25% change and +50 COP -> should notify
        should_notify, details = self.tracker.update_and_check(
            4050.0,
            fx_market=4050.0,
            spot=4045.0,
            official_trm=4020.0,
            official_date="2026-10-23"
        )
        self.assertTrue(should_notify)
        self.assertEqual(details["change_cop"], 50.0)
        self.assertAlmostEqual(details["change_pct"], 1.25, places=2)
        self.assertEqual(details["fx_market"], 4050.0)
        self.assertEqual(details["spot"], 4045.0)

    def test_significant_decrease(self):
        self.tracker.update_and_check(4000.0)
        # 3940.0 is a -1.5% change -> should notify
        should_notify, details = self.tracker.update_and_check(3940.0)
        self.assertTrue(should_notify)
        self.assertEqual(details["change_cop"], -60.0)
        self.assertAlmostEqual(details["change_pct"], -1.5, places=2)

    def test_source_change_resets_comparison_baseline(self):
        self.tracker.update_and_check(4000.0, source="Yahoo")
        should_notify, details = self.tracker.update_and_check(4100.0, source="Spot")
        self.assertFalse(should_notify)
        self.assertEqual(details["reason"], "source_changed")
        self.assertEqual(self.tracker.state["reference_rate"], 4100.0)

        should_notify, details = self.tracker.update_and_check(4110.0, source="Spot")
        self.assertFalse(should_notify)
        self.assertAlmostEqual(details["change_pct"], (10.0 / 4100.0) * 100.0, places=4)

    def test_alert_baseline_advances_only_after_delivery_ack(self):
        self.tracker.update_and_check(4000.0, source="Yahoo")
        should_notify, _ = self.tracker.update_and_check(4050.0, source="Yahoo")
        self.assertTrue(should_notify)
        self.assertEqual(self.tracker.state["reference_rate"], 4000.0)

        self.tracker.mark_alert_sent(4050.0, source="Yahoo")
        self.assertEqual(self.tracker.state["reference_rate"], 4050.0)

    def test_source_endpoint_caches_backup_rates(self):
        from app.rates import fetcher
        from unittest.mock import patch

        fetcher._spot_cache = None
        fetcher._spot_cache_time = None
        fetcher._trm_cache = None
        fetcher._trm_cache_time = None
        with patch("app.rates.fetcher._fetch_json", side_effect=[
            {"rates": {"COP": 4000.0}},
            [{"valor": "4010.0", "vigenciahasta": "2026-10-23T00:00:00"}],
        ]) as fetch:
            self.assertEqual(fetcher.fetch_spot_rate(), 4000.0)
            self.assertEqual(fetcher.fetch_spot_rate(), 4000.0)
            self.assertEqual(fetcher.fetch_official_trm()["trm"], 4010.0)
            self.assertEqual(fetcher.fetch_official_trm()["trm"], 4010.0)
            self.assertEqual(fetch.call_count, 2)

    def test_trm_cache_expires_after_12_hours(self):
        from app.rates import fetcher
        from unittest.mock import patch

        fetcher._trm_cache = None
        fetcher._trm_cache_time = None
        responses = [
            [{"valor": "4010.0", "vigenciahasta": "2026-10-23T00:00:00"}],
            [{"valor": "4020.0", "vigenciahasta": "2026-10-24T00:00:00"}],
        ]
        times = [100.0, 100.0 + 12 * 60 * 60 - 1, 100.0 + 12 * 60 * 60 + 1]
        with patch("app.rates.fetcher.time.monotonic", side_effect=times), patch(
            "app.rates.fetcher._fetch_json", side_effect=responses
        ) as fetch:
            self.assertEqual(fetcher.fetch_official_trm()["trm"], 4010.0)
            self.assertEqual(fetcher.fetch_official_trm()["trm"], 4010.0)
            self.assertEqual(fetcher.fetch_official_trm()["trm"], 4020.0)
            self.assertEqual(fetch.call_count, 2)

if __name__ == "__main__":
    unittest.main()
