import json
import logging
from datetime import datetime, date
from pathlib import Path
from typing import Dict, Any, Tuple, Optional
from app import config

logger = logging.getLogger(__name__)

class RateTracker:
    def __init__(self, state_file: Path = config.STATE_FILE, history_file: Path = config.HISTORY_FILE, settings=None):
        self.state_file = Path(state_file)
        self.history_file = Path(history_file)
        self.settings = settings or {}
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Could not load state file: {e}. Starting fresh.")
        return {}

    def _save_state(self):
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(self.state, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save state to {self.state_file}: {e}")

    def _append_history(self, record: Dict[str, Any]):
        try:
            with open(self.history_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
            self._trim_history()
        except Exception as e:
            logger.error(f"Failed to append history to {self.history_file}: {e}")

    def _trim_history(self):
        """Keep the newest history records within the configured storage cap."""
        max_bytes = config.HISTORY_MAX_BYTES
        if not self.history_file.exists() or self.history_file.stat().st_size <= max_bytes:
            return

        # Trim back to 90% so the file is not rewritten on every subsequent check.
        target_bytes = max_bytes * 9 // 10
        with open(self.history_file, "rb+") as f:
            f.seek(-target_bytes, 2)
            f.readline()  # Discard a partial first record.
            newest_records = f.read()
            f.seek(0)
            f.write(newest_records)
            f.truncate()

    def update_and_check(
        self,
        current_rate: float,
        fx_market: Optional[float] = None,
        spot: Optional[float] = None,
        official_trm: Optional[float] = None,
        official_date: Optional[str] = None,
        source: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Processes a newly fetched exchange rate.
        Returns (should_notify, details_dict).
        """
        now = datetime.now()
        now_iso = now.isoformat()
        today_str = date.today().isoformat()
        source = source or "unknown"

        # Check if it's a new day to reset intraday tracking
        saved_date = self.state.get("date")
        if saved_date != today_str:
            self.state["date"] = today_str
            self.state["day_open_rate"] = current_rate
            self.state["day_high"] = current_rate
            self.state["day_low"] = current_rate
        else:
            self.state["day_high"] = max(self.state.get("day_high", current_rate), current_rate)
            self.state["day_low"] = min(self.state.get("day_low", current_rate), current_rate)

        reference_rate = self.state.get("reference_rate", self.state.get("last_notified_rate"))
        reference_source = self.state.get("reference_source", self.state.get("last_notified_source"))
        last_notified_time_str = self.state.get("last_notified_time")
        
        # Initial run: if no last notified rate exists, initialize baseline
        if reference_rate is None:
            self.state["reference_rate"] = current_rate
            self.state["reference_source"] = source
            # Keep the legacy key for compatibility with existing state files/tools.
            self.state["last_notified_rate"] = current_rate
            self.state["last_checked_rate"] = current_rate
            self.state["last_checked_time"] = now_iso
            self._save_state()
            self._append_history({
                "timestamp": now_iso,
                "rate": current_rate,
                "fx_market": fx_market,
                "spot": spot,
                "official_trm": official_trm,
                "action": "initialized_baseline"
            })
            logger.info(f"Initialized baseline USD/COP rate at ${current_rate:,.2f} COP.")
            return False, {
                "reason": "initial_baseline",
                "current_rate": current_rate,
                "fx_market": fx_market,
                "spot": spot,
                "official_trm": official_trm,
                "official_date": official_date
            }

        # Never compare values from different providers as one continuous series.
        # Also safely re-anchor older state files that did not record their source.
        if reference_source != source:
            self.state["reference_rate"] = current_rate
            self.state["reference_source"] = source
            self.state["last_checked_rate"] = current_rate
            self.state["last_checked_time"] = now_iso
            self.state["day_open_rate"] = current_rate
            self.state["day_high"] = current_rate
            self.state["day_low"] = current_rate
            self._save_state()
            self._append_history({
                "timestamp": now_iso,
                "rate": current_rate,
                "source": source,
                "action": "source_changed_baseline_reset",
            })
            logger.info(f"Rate source changed to {source}; comparison baseline reset.")
            return False, {
                "reason": "source_changed",
                "current_rate": current_rate,
                "fx_market": fx_market,
                "spot": spot,
                "official_trm": official_trm,
                "official_date": official_date,
            }

        change_cop = current_rate - reference_rate
        change_pct = (change_cop / reference_rate) * 100.0

        # Calculate cooldown elapsed time
        minutes_since_last_alert = 999999
        if last_notified_time_str:
            try:
                last_time = datetime.fromisoformat(last_notified_time_str)
                minutes_since_last_alert = (now - last_time).total_seconds() / 60.0
            except Exception:
                pass

        # Determine significant change
        threshold_percent = self.settings.get("THRESHOLD_PERCENT", config.THRESHOLD_PERCENT)
        threshold_cop = self.settings.get("THRESHOLD_ABSOLUTE_COP", config.THRESHOLD_ABSOLUTE_COP)
        cooldown = self.settings.get("NOTIFICATION_COOLDOWN_MINUTES", config.NOTIFICATION_COOLDOWN_MINUTES)
        pct_threshold_met = abs(change_pct) >= threshold_percent
        cop_threshold_met = threshold_cop > 0 and abs(change_cop) >= threshold_cop
        threshold_exceeded = pct_threshold_met or cop_threshold_met

        # Check cooldown: only alert if cooldown expired OR if move is large (>= 2x threshold)
        is_cooldown_active = minutes_since_last_alert < cooldown
        is_very_large_move = abs(change_pct) >= (threshold_percent * 2.0)

        should_notify = threshold_exceeded and (not is_cooldown_active or is_very_large_move)

        details = {
            "current_rate": current_rate,
            "previous_rate": reference_rate,
            "day_open_rate": self.state.get("day_open_rate", current_rate),
            "change_cop": round(change_cop, 2),
            "change_pct": round(change_pct, 4),
            "today_high": self.state.get("day_high", current_rate),
            "today_low": self.state.get("day_low", current_rate),
            "fx_market": fx_market,
            "spot": spot,
            "official_trm": official_trm,
            "official_date": official_date,
            "threshold_met": threshold_exceeded,
            "cooldown_active": is_cooldown_active,
            "minutes_since_last_alert": round(minutes_since_last_alert, 1)
        }

        # Update last checked rate
        self.state["last_checked_rate"] = current_rate
        self.state["last_checked_time"] = now_iso

        self._save_state()

        # Log history
        self._append_history({
            "timestamp": now_iso,
            "rate": current_rate,
            "fx_market": fx_market,
            "spot": spot,
            "official_trm": official_trm,
            "change_cop": details["change_cop"],
            "change_pct": details["change_pct"],
            "source": source,
            "alert_candidate": should_notify,
        })

        return should_notify, details

    def mark_alert_sent(self, current_rate: float, source: Optional[str] = None) -> None:
        """Advance the comparison baseline only after Telegram confirms delivery."""
        now_iso = datetime.now().isoformat()
        source = source or "unknown"
        self.state["reference_rate"] = current_rate
        self.state["reference_source"] = source
        self.state["last_notified_rate"] = current_rate
        self.state["last_notified_time"] = now_iso
        self.state["last_notified_source"] = source
        self._save_state()
        self._append_history({
            "timestamp": now_iso,
            "rate": current_rate,
            "source": source,
            "action": "alert_sent",
        })
