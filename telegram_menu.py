import logging
import threading
import time
from typing import Any, Dict, Optional

import config

logger = logging.getLogger(__name__)

# Settings exposed in the Telegram menu, with display metadata and validation.
SETTING_SPECS = {
    "THRESHOLD_PERCENT": {
        "label": "Threshold %",
        "emoji": "💹",
        "cast": float,
        "validate": lambda v: v > 0,
        "hint": "positive number, e.g. 0.5",
    },
    "THRESHOLD_ABSOLUTE_COP": {
        "label": "Threshold COP",
        "emoji": "💱",
        "cast": float,
        "validate": lambda v: v >= 0,
        "hint": "0 or more, e.g. 25 (0 disables)",
    },
    "CHECK_INTERVAL_SECONDS": {
        "label": "Check interval (s)",
        "emoji": "⏱️",
        "cast": int,
        "validate": lambda v: v >= 10,
        "hint": "10 or more, e.g. 300",
    },
    "NOTIFICATION_COOLDOWN_MINUTES": {
        "label": "Cooldown (min)",
        "emoji": "❄️",
        "cast": int,
        "validate": lambda v: v >= 0,
        "hint": "0 or more, e.g. 15",
    },
}

# chat_id -> setting key currently awaiting a new value
_pending: Dict[Any, str] = {}


def _current_value(key: str):
    return getattr(config, key)


def _keyboard() -> Dict[str, Any]:
    buttons = []
    for key, spec in SETTING_SPECS.items():
        buttons.append([
            {"text": f"{spec['emoji']} {spec['label']}: {_current_value(key)}", "callback_data": f"set:{key}"}
        ])
    return {"inline_keyboard": buttons}


def _settings_text() -> str:
    lines = ["⚙️ <b>Tracker Settings</b>", ""]
    for key, spec in SETTING_SPECS.items():
        lines.append(f"{spec['emoji']} <b>{spec['label']}:</b> <code>{_current_value(key)}</code>")
    lines.extend([
        "",
        "Tap a setting to change it, then send the new value.",
        "Send /settings anytime to reopen this menu.",
    ])
    return "\n".join(lines)


def _send_menu(notifier, chat_id, message_id=None):
    text = _settings_text()
    markup = _keyboard()
    if message_id:
        notifier.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=markup)
    else:
        notifier.send_message(text, chat_id=chat_id, reply_markup=markup)


def _handle_message(notifier, chat_id, text):
    if text is None:
        return

    stripped = text.strip()

    if stripped in ("/settings", "/menu", "⚙️ Settings", "Settings"):
        _pending.pop(chat_id, None)
        _send_menu(notifier, chat_id)
        return

    if stripped == "/cancel":
        if _pending.pop(chat_id, None):
            notifier.send_message("❌ Cancelled.", chat_id=chat_id)
        return

    key = _pending.get(chat_id)
    if key:
        spec = SETTING_SPECS[key]
        try:
            value = spec["cast"](stripped.replace(",", "."))
        except (ValueError, TypeError):
            notifier.send_message(
                f"⚠️ '{stripped}' is not a valid number for {spec['label']}.\n"
                f"Send {spec['hint']}.",
                chat_id=chat_id,
            )
            return
        if not spec["validate"](value):
            notifier.send_message(
                f"⚠️ {value} is out of range for {spec['label']}.\n"
                f"Send {spec['hint']}.",
                chat_id=chat_id,
            )
            return
        config.save_setting(key, value)
        _pending.pop(chat_id, None)
        logger.info(f"Setting '{key}' updated to {value} from Telegram chat.")
        notifier.send_message(f"✅ {spec['label']} set to <code>{value}</code>.", chat_id=chat_id)
        _send_menu(notifier, chat_id)
        return

    notifier.send_message("Send /settings to open the settings menu.", chat_id=chat_id)


def _handle_callback(notifier, chat_id, message_id, callback_id, data):
    notifier.answer_callback_query(callback_id)
    if not data or not data.startswith("set:"):
        return
    key = data.split(":", 1)[1]
    if key not in SETTING_SPECS:
        return
    spec = SETTING_SPECS[key]
    _pending[chat_id] = key
    notifier.send_message(
        f"{spec['emoji']} <b>{spec['label']}</b>\n"
        f"Current: <code>{_current_value(key)}</code>\n\n"
        f"Send the new value ({spec['hint']}).",
        chat_id=chat_id,
    )


def _handle_update(update: Dict[str, Any], notifier):
    callback = update.get("callback_query")
    if callback:
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        _handle_callback(
            notifier,
            chat_id=chat.get("id"),
            message_id=message.get("message_id"),
            callback_id=callback.get("id"),
            data=callback.get("data"),
        )
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat = message.get("chat") or {}
    _handle_message(notifier, chat.get("id"), message.get("text"))


def _poll_loop(notifier):
    logger.info("Telegram command poller started. Send /settings in the chat to open the menu.")
    offset = None
    while True:
        try:
            updates = notifier.get_updates(
                offset=offset,
                timeout=30,
                allowed_updates=["message", "callback_query"],
            )
        except Exception as e:
            logger.warning(f"Telegram getUpdates failed: {e}")
            time.sleep(5)
            continue

        if not updates or not updates.get("ok"):
            time.sleep(5)
            continue

        for update in updates.get("result", []):
            if update.get("update_id") is not None:
                offset = update["update_id"] + 1
            try:
                _handle_update(update, notifier)
            except Exception as e:
                logger.warning(f"Error handling Telegram update: {e}")


def start_polling(notifier) -> Optional[threading.Thread]:
    """Start a daemon thread that long-polls Telegram for /settings commands."""
    if not notifier.token:
        logger.info("Telegram bot token not set; settings menu disabled.")
        return None
    thread = threading.Thread(
        target=_poll_loop,
        args=(notifier,),
        daemon=True,
        name="telegram-command-poller",
    )
    thread.start()
    return thread
