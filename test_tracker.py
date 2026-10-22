import unittest
import tempfile
import shutil
from pathlib import Path
from tracker import RateTracker
import config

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

if __name__ == "__main__":
    unittest.main()
