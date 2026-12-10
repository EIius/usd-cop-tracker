import json
import logging
import urllib.request
import urllib.error
from datetime import datetime
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

class TelegramNotifier:
    def __init__(self, token: str, chat_id: str):
        self.token = token.strip()
        self.chat_id = str(chat_id).strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def _make_request(self, method: str, data: Optional[Dict[str, Any]] = None, timeout: int = 12) -> Optional[Dict[str, Any]]:
        if not self.token:
            logger.error("Telegram bot token is not configured.")
            return None

        url = f"https://api.telegram.org/bot{self.token}/{method}"
        headers = {"Content-Type": "application/json"}
        payload = json.dumps(data).encode("utf-8") if data else None

        req = urllib.request.Request(url, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status == 200:
                    return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", errors="ignore")
            logger.error(f"Telegram API HTTP error {e.code}: {error_body}")
        except Exception as e:
            logger.error(f"Telegram API request failed: {e}")
        return None

    def send_message(
        self,
        text: str,
        parse_mode: str = "HTML",
        reply_markup: Optional[Dict[str, Any]] = None,
        chat_id: Optional[str] = None,
    ) -> bool:
        if not self.token:
            logger.error("Cannot send Telegram message: bot token is missing.")
            return False

        payload = {
            "chat_id": chat_id or self.chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        res = self._make_request("sendMessage", payload)
        return bool(res and res.get("ok"))

    def send_price_alert(
        self,
        current_rate: float,
        previous_rate: float,
        day_open_rate: Optional[float],
        change_cop: float,
        change_pct: float,
        today_high: float,
        today_low: float,
        fx_market: Optional[float] = None,
        spot_rate: Optional[float] = None,
        official_trm: Optional[float] = None,
        official_date: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> bool:
        """
        Sends an aesthetically formatted price change alert with all 3 indices.
        """
        is_up = change_cop >= 0
        direction_emoji = "🔺" if is_up else "🔻"
        sign = "+" if is_up else ""
        alert_title = "USD/COP Significant Increase" if is_up else "USD/COP Significant Drop"

        time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        lines = [
            f"{direction_emoji} <b>{alert_title}</b>",
            "",
            f"💵 <b>Current Primary Rate:</b> <code>${current_rate:,.2f} COP</code>",
            f"📊 <b>Change:</b> <b>{sign}{change_pct:.2f}%</b> ({sign}${change_cop:,.2f} COP)",
            f"⏱ <b>Comparison Baseline:</b> ${previous_rate:,.2f} COP",
        ]

        if day_open_rate:
            day_change = current_rate - day_open_rate
            day_pct = (day_change / day_open_rate) * 100
            day_sign = "+" if day_change >= 0 else ""
            lines.append(f"📅 <b>Intraday vs Open:</b> {day_sign}{day_pct:.2f}% (${day_open_rate:,.2f})")

        lines.append(f"📈 <b>Today's Range:</b> ${today_low:,.2f} - ${today_high:,.2f} COP")
        lines.append("")
        lines.append("📌 <b>Market Indices:</b>")

        if fx_market:
            lines.append(f"  • <b>FX Live (Primary):</b> ${fx_market:,.2f} COP")
        if spot_rate:
            lines.append(f"  • <b>Spot Rate:</b> ${spot_rate:,.2f} COP")
        if official_trm:
            date_info = f" ({official_date})" if official_date else ""
            lines.append(f"  • <b>Official TRM:</b> ${official_trm:,.2f} COP{date_info}")

        lines.extend([
            "",
            f"🕒 <i>{time_str}</i>"
        ])

        return self.send_message("\n".join(lines), chat_id=chat_id)

    def send_test_message(self, rates_data: Optional[Dict[str, Any]] = None) -> bool:
        """Sends a verification message to confirm credentials and previews current indices."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "🤖 <b>USD/COP Tracker Bot Test</b>",
            "",
            "✅ Your Telegram bot is connected successfully!",
            f"🕒 Current bot time: {now}",
        ]

        if rates_data:
            lines.append("")
            lines.append("📊 <b>Current Rates Preview:</b>")
            if rates_data.get("fx_market"):
                lines.append(f"  • <b>FX Live:</b> ${rates_data['fx_market']:,.2f} COP")
            if rates_data.get("spot"):
                lines.append(f"  • <b>Spot Rate:</b> ${rates_data['spot']:,.2f} COP")
            if rates_data.get("official_trm"):
                dt = f" ({rates_data['official_date']})" if rates_data.get("official_date") else ""
                lines.append(f"  • <b>Official TRM:</b> ${rates_data['official_trm']:,.2f} COP{dt}")

        lines.extend([
            "",
            "You will receive alerts here whenever USD to COP makes a significant move."
        ])

        return self.send_message("\n".join(lines))

    def get_updates(
        self,
        offset: Optional[int] = None,
        timeout: int = 0,
        allowed_updates: Optional[list] = None,
    ) -> Optional[Dict[str, Any]]:
        """Fetches incoming updates; used to discover chat IDs and to poll commands."""
        data: Dict[str, Any] = {}
        if offset is not None:
            data["offset"] = offset
        if timeout:
            data["timeout"] = timeout
        if allowed_updates:
            data["allowed_updates"] = allowed_updates
        return self._make_request("getUpdates", data or None, timeout=timeout + 15)

    def edit_message_text(
        self,
        chat_id: str,
        message_id: int,
        text: str,
        parse_mode: str = "HTML",
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> bool:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        res = self._make_request("editMessageText", payload)
        return bool(res and res.get("ok"))

    def answer_callback_query(self, callback_query_id: str, text: Optional[str] = None) -> bool:
        payload: Dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        res = self._make_request("answerCallbackQuery", payload)
        return bool(res and res.get("ok"))
