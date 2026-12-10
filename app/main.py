import argparse
import logging
import sys
import time
from datetime import datetime
from typing import Optional

# Ensure standard output and error support UTF-8 on Windows consoles
if sys.platform.startswith("win"):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from app import config
from app.rates.fetcher import get_current_rates
from app.telegram import menu as telegram_menu
from app.telegram.notifier import TelegramNotifier
from app.rates.tracker import RateTracker
from app.users.store import Users

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("usd_cop_tracker")

def handle_get_chat_id(notifier: TelegramNotifier):
    """Utility to display incoming Telegram updates so the user can easily find their chat ID."""
    if not notifier.token:
        print("\n❌ Error: TELEGRAM_BOT_TOKEN is not set.")
        print("Please set your bot token in your .env file or environment variable first.")
        print("Example:\nTELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRstUVwxYZ\n")
        return

    print("\n🔍 Fetching latest updates from Telegram...")
    res = notifier.get_updates()
    if not res or not res.get("ok"):
        print(f"❌ Could not retrieve updates from Telegram API. Check your bot token.")
        return

    updates = res.get("result", [])
    if not updates:
        print("\n⚠️ No messages found in bot updates.")
        print("👉 Steps to find your Chat ID:")
        print("1. Open Telegram and search for your bot.")
        print("2. Press 'START' or send any message (e.g. 'hello') to the bot.")
        print("3. Run this command again: python -m app.main --get-chat-id\n")
        return

    print("\n✅ Found incoming messages! Here are the detected chat IDs:")
    seen_chats = set()
    for upd in reversed(updates):
        msg = upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member")
        if not msg:
            continue
        chat = msg.get("chat", {})
        chat_id = chat.get("id")
        if chat_id and chat_id not in seen_chats:
            seen_chats.add(chat_id)
            chat_type = chat.get("type", "unknown")
            name = chat.get("username") or chat.get("first_name") or chat.get("title") or "Unnamed"
            print(f"  • Chat ID: {chat_id} (Type: {chat_type}, Name: @{name})")

    print("\nCopy the Chat ID above and put it in your .env file:")
    print(f"TELEGRAM_CHAT_ID={list(seen_chats)[0] if seen_chats else '<your-chat-id>'}\n")

def handle_test(notifier: TelegramNotifier):
    """Sends a test notification to Telegram to verify setup."""
    if not notifier.token or not notifier.chat_id:
        print("\n❌ Error: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must both be set in .env")
        print("Run 'python -m app.main --get-chat-id' if you don't know your Chat ID.\n")
        return

    print("📤 Fetching current 3 indices and sending test notification to Telegram...")
    rates_data = get_current_rates()
    success = notifier.send_test_message(rates_data=rates_data)
    if success:
        print("✅ Success! Check your Telegram chat - message received with 3 index preview.")
    else:
        print("❌ Failed to send Telegram message. Please check token and chat ID.")

def check_rates_and_notify(tracker: RateTracker, notifier: TelegramNotifier, rates_data=None, chat_id=None) -> None:
    rates_data = rates_data if rates_data is not None else get_current_rates()
    current_rate = rates_data.get("rate")
    fx_market = rates_data.get("fx_market")
    spot = rates_data.get("spot")
    official_trm = rates_data.get("official_trm")
    official_date = rates_data.get("official_date")

    if current_rate is None:
        logger.error("Could not obtain exchange rate from any source. Skipping check.")
        return

    source_info = rates_data.get("source", "unknown")
    indices = []
    if fx_market:
        indices.append(f"FX ${fx_market:,.2f}")
    if spot:
        indices.append(f"Spot ${spot:,.2f}")
    if official_trm:
        indices.append(f"TRM ${official_trm:,.2f} ({official_date})")
    logger.info(f"Primary Rate ({source_info}): ${current_rate:,.2f} COP | " + " | ".join(indices))

    should_notify, details = tracker.update_and_check(
        current_rate,
        fx_market=fx_market,
        spot=spot,
        official_trm=official_trm,
        official_date=official_date,
        source=source_info,
    )

    if should_notify:
        logger.info(
            f"🚨 Significant change detected: {details['change_pct']:+.2f}% "
            f"({details['change_cop']:+,.2f} COP). Sending Telegram alert..."
        )
        if notifier.is_configured:
            sent = notifier.send_price_alert(
                current_rate=details["current_rate"],
                previous_rate=details["previous_rate"],
                day_open_rate=details["day_open_rate"],
                change_cop=details["change_cop"],
                change_pct=details["change_pct"],
                today_high=details["today_high"],
                today_low=details["today_low"],
                fx_market=details.get("fx_market"),
                spot_rate=details.get("spot"),
                official_trm=details.get("official_trm"),
                official_date=details.get("official_date"),
                chat_id=chat_id,
            )
            if sent:
                tracker.mark_alert_sent(details["current_rate"], source_info)
                logger.info("✅ Telegram alert sent successfully.")
            else:
                logger.error("❌ Failed to send Telegram alert.")
        else:
            logger.warning("Telegram notifier is not configured. Alert not sent.")
    else:
        if details.get("reason") == "initial_baseline":
            logger.info("Baseline recorded. Future significant changes will trigger alerts.")
        elif details.get("reason") == "source_changed":
            logger.info("New rate source baseline recorded; waiting for the next comparable reading.")
        else:
            logger.info(
                f"No significant change. Diff: {details['change_pct']:+.2f}% "
                f"({details['change_cop']:+,.2f} COP) vs comparison baseline (Threshold: {config.THRESHOLD_PERCENT}% / {config.THRESHOLD_ABSOLUTE_COP} COP)"
            )

def check_all_users(store: Users, notifier: TelegramNotifier, force=True, owner_interval=None):
    now = time.time()
    users = store.all_users() if force else store.due_users(now, owner_interval)
    if not users:
        return
    rates = get_current_rates()
    if rates.get("rate") is None:
        logger.error("Could not obtain exchange rate from any source. Skipping check.")
        return
    for chat_id, settings in users:
        if not store.authorized(chat_id):
            continue
        state_file = config.STATE_FILE if store.is_owner(chat_id) else config.DATA_DIR / f"state_{chat_id}.json"
        tracker = RateTracker(state_file=state_file, history_file=config.HISTORY_FILE, settings=settings)
        check_rates_and_notify(tracker, notifier, rates_data=rates, chat_id=chat_id)
        store.mark_checked(chat_id, now)


def run_loop(store: Users, notifier: TelegramNotifier, interval: Optional[int] = None):
    start_interval = interval if interval is not None else config.CHECK_INTERVAL_SECONDS
    logger.info("==================================================")
    logger.info(
        f"🚀 USD/COP Tracker Started | interval={start_interval}s "
        f"| threshold ±{config.THRESHOLD_PERCENT}% / ±{config.THRESHOLD_ABSOLUTE_COP} COP "
        f"| cooldown {config.NOTIFICATION_COOLDOWN_MINUTES}m "
        f"| Telegram {'configured' if notifier.is_configured else 'NOT configured'} "
        f"| menu {'/settings' if notifier.token else 'off'}"
    )
    logger.info("==================================================")

    telegram_menu.start_polling(notifier, store)

    try:
        while True:
            check_all_users(store, notifier, force=False, owner_interval=interval)
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("\n🛑 USD/COP Tracker stopped by user.")
        sys.exit(0)

def main():
    parser = argparse.ArgumentParser(description="USD to COP Telegram Exchange Rate Tracker")
    parser.add_argument("--once", action="store_true", help="Run a single rate check and exit (for cron / Task Scheduler)")
    parser.add_argument("--test", action="store_true", help="Send a test notification to Telegram to verify credentials")
    parser.add_argument("--get-chat-id", action="store_true", help="Help retrieve your Telegram Chat ID")
    parser.add_argument("--interval", type=int, default=None, help="Check interval in seconds (default: from config, 300)")

    args = parser.parse_args()

    notifier = TelegramNotifier(token=config.TELEGRAM_BOT_TOKEN, chat_id=config.TELEGRAM_CHAT_ID)

    if args.get_chat_id:
        handle_get_chat_id(notifier)
        return

    if args.test:
        handle_test(notifier)
        return

    store = Users()
    if args.once:
        check_all_users(store, notifier)
        return

    run_loop(store, notifier, interval=args.interval)

if __name__ == "__main__":
    main()
