import logging
import html
import math
import threading
import time
from datetime import datetime, timezone

import config

logger = logging.getLogger(__name__)
SETTING_SPECS = {
    "THRESHOLD_PERCENT": ("Threshold %", float, lambda v: math.isfinite(v) and 0 < v <= 100),
    "THRESHOLD_ABSOLUTE_COP": ("Threshold COP", float, lambda v: math.isfinite(v) and 0 <= v <= 1000000),
    "NOTIFICATION_COOLDOWN_MINUTES": ("Cooldown (min)", int, lambda v: 0 <= v <= 10080),
    "CHECK_INTERVAL_SECONDS": ("Shared check interval (s), owner only", int, lambda v: 10 <= v <= 86400),
}
_pending = {}


def _value(store, chat, key):
    return store.settings(chat).get(key, getattr(config, key))


def _menu(notifier, store, chat):
    keys = [k for k in SETTING_SPECS if k != "CHECK_INTERVAL_SECONDS" or store.is_owner(chat)]
    buttons = [[{"text": f"{SETTING_SPECS[k][0]}: {_value(store, chat, k)}", "callback_data": f"set:{k}"}] for k in keys]
    notifier.send_message("⚙️ <b>Your settings</b>\nTap a setting and send a new value. Use /cancel to cancel.", chat_id=chat, reply_markup={"inline_keyboard": buttons})


def _handle_update(update, notifier, store):
    callback = update.get("callback_query")
    message = (callback or {}).get("message") if callback else update.get("message")
    if not message:
        return
    chat = message.get("chat") or {}
    sender = (callback or {}).get("from") if callback else message.get("from")
    sender = sender or {}
    chat_id = str(chat.get("id", ""))
    # Only private chats where sender and chat IDs match can exercise access.
    if chat.get("type") != "private" or chat_id != str(sender.get("id", "")):
        return
    if callback:
        notifier.answer_callback_query(callback.get("id"))
        if not store.authorized(chat_id):
            return
        data = callback.get("data", "")
        key = data[4:] if data.startswith("set:") else ""
        if key not in SETTING_SPECS or (key == "CHECK_INTERVAL_SECONDS" and not store.is_owner(chat_id)):
            return
        _pending[chat_id] = key
        notifier.send_message(f"Send a new value for {SETTING_SPECS[key][0]}.", chat_id=chat_id)
        return
    text = (message.get("text") or "").strip()
    parts = text.split()
    command = parts[0].split("@", 1)[0] if parts else ""
    if command == "/start" and len(parts) == 2:
        if store.authorized(chat_id):
            notifier.send_message("You already have access. Send /settings.", chat_id=chat_id)
        elif store.redeem(parts[1], chat_id, ("@" + sender["username"]) if sender.get("username") else sender.get("first_name", "")):
            notifier.send_message("✅ Invitation accepted. Send /settings to configure your alerts.", chat_id=chat_id)
        else:
            notifier.send_message("This invitation is invalid, expired, or already used.", chat_id=chat_id)
        return
    if not store.authorized(chat_id):
        notifier.send_message("An invitation is required to use this bot.", chat_id=chat_id)
        return
    if command == "/cancel":
        _pending.pop(chat_id, None)
        notifier.send_message("Cancelled.", chat_id=chat_id)
    elif command in ("/start", "/settings", "/menu"):
        _pending.pop(chat_id, None)
        _menu(notifier, store, chat_id)
    elif command == "/invite" and store.is_owner(chat_id):
        info = notifier._make_request("getMe")
        username = (info or {}).get("result", {}).get("username")
        if not username:
            notifier.send_message("Could not get the bot username. Try again.", chat_id=chat_id)
            return
        invite_id, token = store.create_invite()
        notifier.send_message(f"Invite I{invite_id} (single use, expires in 24 hours):\nhttps://t.me/{username}?start={token}\nRevoke with /revoke I{invite_id}", chat_id=chat_id)
    elif command == "/invites" and store.is_owner(chat_id):
        invites = store.active_invites()
        users = [(user, name) for user, name in store.list_users() if not store.is_owner(user)]
        invite_lines = [f"<code>I{i}</code> — expires {datetime.fromtimestamp(exp, timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}" for i, exp in invites]
        user_lines = [f"<code>U{user}</code> — {html.escape(name) or 'User'}" for user, name in users]
        notifier.send_message("Pending invitations:\n" + ("\n".join(invite_lines) if invite_lines else "None") + "\n\nPeople with access:\n" + ("\n".join(user_lines) if user_lines else "None") + "\n\nUse /revoke followed by the ID shown.", chat_id=chat_id)
    elif command == "/revoke" and store.is_owner(chat_id):
        target = parts[1].upper() if len(parts) == 2 else ""
        ok = False
        if target.startswith("I") and target[1:].isdigit():
            ok = store.revoke_invite(int(target[1:]))
        elif target.startswith("U") and target[1:].isdigit():
            ok = store.remove_user(target[1:])
            if ok:
                _pending.pop(target[1:], None)
        notifier.send_message("Access revoked." if ok else "No active entry found. Use /invites to see the IDs.", chat_id=chat_id)
    elif chat_id in _pending:
        key = _pending[chat_id]
        label, cast, validate = SETTING_SPECS[key]
        try:
            value = cast(text.replace(",", "."))
            if not validate(value):
                raise ValueError()
        except (ValueError, OverflowError):
            notifier.send_message(f"Invalid value for {label}. Try again or send /cancel.", chat_id=chat_id)
            return
        if store.set_setting(chat_id, key, value):
            if key == "CHECK_INTERVAL_SECONDS":
                config.save_setting(key, value)
            _pending.pop(chat_id, None)
            notifier.send_message(f"✅ {label} set to {value}.", chat_id=chat_id)
    else:
        notifier.send_message("Send /settings to configure alerts." + (" Owner commands: /invite, /invites, /revoke ID." if store.is_owner(chat_id) else ""), chat_id=chat_id)


def _poll_loop(notifier, store):
    offset = None
    while True:
        updates = notifier.get_updates(offset=offset, timeout=30, allowed_updates=["message", "callback_query"])
        if not updates or not updates.get("ok"):
            time.sleep(5)
            continue
        for update in updates.get("result", []):
            offset = update.get("update_id", -1) + 1
            try:
                _handle_update(update, notifier, store)
            except Exception:
                logger.exception("Error handling Telegram update")


def start_polling(notifier, store):
    if not notifier.token:
        return None
    thread = threading.Thread(target=_poll_loop, args=(notifier, store), daemon=True, name="telegram-command-poller")
    thread.start()
    return thread
