import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from users import Users
from tracker import RateTracker
import telegram_menu

class Notifier:
    def __init__(self): self.messages = []
    def send_message(self, text, **kwargs): self.messages.append((text, kwargs)); return True
    def answer_callback_query(self, *args): return True
    def _make_request(self, method): return {"result": {"username": "example_bot"}}

class MultiUserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Users(Path(self.tmp.name) / "users.db", owner="123")
        self.bot = Notifier()
        telegram_menu._pending.clear()
    def tearDown(self): self.tmp.cleanup()
    def send(self, user, text, chat_type="private"):
        telegram_menu._handle_update({"message": {"chat": {"id": user, "type": chat_type}, "from": {"id": user}, "text": text}}, self.bot, self.store)
    def test_invites_single_use_revocation_and_private_owner(self):
        self.send(456, "/invite")
        self.assertEqual(self.store.active_invites(), [])
        self.send(123, "/invite", "group")
        self.assertEqual(self.store.active_invites(), [])
        self.send(123, "/invite")
        invite_id, _ = self.store.active_invites()[0]
        token = self.bot.messages[-1][0].split("?start=")[1].split()[0]
        self.send(456, "/start " + token)
        self.assertTrue(self.store.authorized(456))
        self.send(789, "/start " + token)
        self.assertFalse(self.store.authorized(789))
        self.assertFalse(self.store.revoke_invite(invite_id))
        invite_id, token = self.store.create_invite()
        self.send(123, "/invites")
        self.assertIn(f"I{invite_id}", self.bot.messages[-1][0])
        self.assertIn("U456", self.bot.messages[-1][0])
        self.send(123, f"/revoke I{invite_id}")
        self.send(789, "/start " + token)
        self.assertFalse(self.store.authorized(789))
    def test_expired_invite(self):
        with patch("users.time.time", return_value=100):
            _, token = self.store.create_invite()
        with patch("users.time.time", return_value=86500):
            self.assertFalse(self.store.redeem(token, 456))

    def test_owner_can_remove_user_and_old_invite_cannot_be_reused(self):
        _, token = self.store.create_invite()
        self.assertTrue(self.store.redeem(token, 456, "Alice"))
        self.send(789, "/revoke U456")
        self.assertTrue(self.store.authorized(456))
        self.send(123, "/invites")
        self.assertIn("Alice", self.bot.messages[-1][0])
        self.assertIn("U456", self.bot.messages[-1][0])
        self.send(123, "/revoke U456")
        self.assertFalse(self.store.authorized(456))
        self.send(456, "/start " + token)
        self.assertFalse(self.store.authorized(456))
        self.send(123, "/revoke U123")
        self.assertTrue(self.store.authorized(123))

    def test_removed_user_gets_no_future_alerts(self):
        import main
        _, token = self.store.create_invite()
        self.store.redeem(token, 456)
        self.store.remove_user(456)
        delivered = []
        class AlertNotifier:
            is_configured = True
            def send_price_alert(self, **kwargs):
                delivered.append(kwargs["chat_id"])
                return True
        with patch("main.config.DATA_DIR", Path(self.tmp.name)), \
             patch("main.config.STATE_FILE", Path(self.tmp.name) / "owner.json"), \
             patch("main.config.HISTORY_FILE", Path(self.tmp.name) / "history.jsonl"), \
             patch("main.get_current_rates", side_effect=[{"rate": 4000, "source": "Yahoo"}, {"rate": 4050, "source": "Yahoo"}]):
            main.check_all_users(self.store, AlertNotifier())
            main.check_all_users(self.store, AlertNotifier())
        self.assertEqual(delivered, ["123"])
    def test_settings_and_baselines_are_independent(self):
        _, token = self.store.create_invite()
        self.assertTrue(self.store.redeem(token, 456))
        self.store.set_setting(456, "THRESHOLD_PERCENT", 10)
        self.store.set_setting(456, "THRESHOLD_ABSOLUTE_COP", 0)
        a = RateTracker(Path(self.tmp.name)/"a.json", Path(self.tmp.name)/"history", {})
        b = RateTracker(Path(self.tmp.name)/"b.json", Path(self.tmp.name)/"history", self.store.settings(456))
        a.update_and_check(4000, source="fx")
        b.update_and_check(4000, source="fx")
        self.assertTrue(a.update_and_check(4050, source="fx")[0])
        self.assertFalse(b.update_and_check(4050, source="fx")[0])
        self.assertNotIn("THRESHOLD_PERCENT", self.store.settings(123))

    def test_alerts_go_to_each_user(self):
        import main
        _, token = self.store.create_invite()
        self.assertTrue(self.store.redeem(token, 456))
        delivered = []
        class AlertNotifier:
            is_configured = True
            def send_price_alert(self, **kwargs):
                delivered.append(kwargs["chat_id"])
                return True
        def rates(rate):
            return {"rate": rate, "fx_market": rate, "source": "Yahoo"}
        with patch("main.config.DATA_DIR", Path(self.tmp.name)), \
             patch("main.config.STATE_FILE", Path(self.tmp.name) / "owner.json"), \
             patch("main.config.HISTORY_FILE", Path(self.tmp.name) / "history.jsonl"), \
             patch("main.get_current_rates", side_effect=[rates(4000), rates(4050)]):
            main.check_all_users(self.store, AlertNotifier())
            main.check_all_users(self.store, AlertNotifier())
        self.assertEqual(set(delivered), {"123", "456"})

if __name__ == "__main__": unittest.main()
