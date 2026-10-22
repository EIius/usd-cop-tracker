import argparse
import io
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

import config
from fetcher import get_current_rates
import telegram_menu
from telegram_notifier import TelegramNotifier
from tracker import RateTracker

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
        print("3. Run this command again: python main.py --get-chat-id\n")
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
        print("Run 'python main.py --get-chat-id' if you don't know your Chat ID.\n")
        return

    print("📤 Fetching current 3 indices and sending test notification to Telegram...")
    rates_data = get_current_rates()
    success = notifier.send_test_message(rates_data=rates_data)
    if success:
        print("✅ Success! Check your Telegram chat - message received with 3 index preview.")
    else:
        print("❌ Failed to send Telegram message. Please check token and chat ID.")

def check_rates_and_notify(tracker: RateTracker, notifier: TelegramNotifier) -> None:
    rates_data = get_current_rates()
    current_rate = rates_data.get("rate")
    fx_market = rates_data.get("fx_market")
    spot = rates_data.get("spot")
    official_trm = rates_data.get("official_trm")
    official_date = rates_data.get("official_date")

    if current_rate is None:
        logger.error("Could not obtain exchange rate from any source. Skipping check.")
        return

    source_info = rates_data.get("source", "unknown")
    logger.info(f"Primary Rate ({source_info}): ${current_rate:,.2f} COP")
    if fx_market:
        logger.info(f"  📊 FX Live (Yahoo): ${fx_market:,.2f} COP")
    if spot:
        logger.info(f"  🏦 Spot (ER-API):    ${spot:,.2f} COP")
    if official_trm:
        logger.info(f"  🏛 Official TRM:     ${official_trm:,.2f} COP (Date: {official_date})")

    should_notify, details = tracker.update_and_check(
        current_rate,
        fx_market=fx_market,
        spot=spot,
        official_trm=official_trm,
        official_date=official_date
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
                official_date=details.get("official_date")
            )
            if sent:
                logger.info("✅ Telegram alert sent successfully.")
            else:
                logger.error("❌ Failed to send Telegram alert.")
        else:
            logger.warning("Telegram notifier is not configured. Alert not sent.")
    else:
        if details.get("reason") == "initial_baseline":
            logger.info("Baseline recorded. Future significant changes will trigger alerts.")
        else:
            logger.info(
                f"No significant change. Diff: {details['change_pct']:+.2f}% "
                f"({details['change_cop']:+,.2f} COP) vs last alert (Threshold: {config.THRESHOLD_PERCENT}% / {config.THRESHOLD_ABSOLUTE_COP} COP)"
            )

def run_loop(tracker: RateTracker, notifier: TelegramNotifier, interval: Optional[int] = None):
    start_interval = interval if interval is not None else config.CHECK_INTERVAL_SECONDS
    logger.info("==================================================")
    logger.info("🚀 USD/COP Telegram Tracker Started")
    logger.info(f"⏱  Check interval: {start_interval} seconds (~{start_interval/60:.1f} mins)")
    logger.info(f"🎯 Threshold: ±{config.THRESHOLD_PERCENT}% or ±{config.THRESHOLD_ABSOLUTE_COP} COP")
    logger.info(f"❄️  Cooldown: {config.NOTIFICATION_COOLDOWN_MINUTES} minutes")
    logger.info(f"📈 Primary Index: FX Market (Yahoo Finance)")
    logger.info(f"📌 Tracked Indices: FX Live, Spot Rate, Official TRM")
    logger.info(f"📱 Telegram Configured: {'Yes' if notifier.is_configured else 'No (Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env)'}")
    logger.info(f"⚙️ Settings Menu: {'/settings in Telegram' if notifier.token else 'Disabled (no bot token)'}")
    logger.info("==================================================")

    telegram_menu.start_polling(notifier)

    try:
        while True:
            check_rates_and_notify(tracker, notifier)
            wait = interval if interval is not None else config.CHECK_INTERVAL_SECONDS
            time.sleep(wait)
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
    tracker = RateTracker()

    if args.get_chat_id:
        handle_get_chat_id(notifier)
        return

    if args.test:
        handle_test(notifier)
        return

    if args.once:
        check_rates_and_notify(tracker, notifier)
        return

    run_loop(tracker, notifier, interval=args.interval)

if __name__ == "__main__":
    main()
