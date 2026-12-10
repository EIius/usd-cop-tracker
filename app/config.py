import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Base directory of the project
BASE_DIR = Path(__file__).resolve().parent.parent

# Data directory and files
DATA_DIR = BASE_DIR / "data"
STATE_FILE = DATA_DIR / "state.json"
HISTORY_FILE = DATA_DIR / "history.jsonl"
SETTINGS_FILE = DATA_DIR / "settings.json"
# Reserve 200 MB for rate history and 50 MB for Docker's rotated console logs.
HISTORY_MAX_BYTES = 200_000_000

def load_env_file(filepath: Path = None):
    """Simple .env file loader that doesn't strictly depend on external libraries."""
    if filepath is None:
        filepath = BASE_DIR / ".env"

    if not filepath.exists():
        return

    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                # Do not overwrite if already set in environment
                if key not in os.environ:
                    os.environ[key] = val

# Load .env file automatically
load_env_file()

# Telegram Settings
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

def _load_runtime_settings() -> dict:
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        logger.warning(f"Could not load runtime settings from {SETTINGS_FILE}: {e}")
        return {}

_runtime_settings = _load_runtime_settings()

def _get_setting(name: str, default: str):
    # Values tweaked from the Telegram chat override environment / .env values.
    if name in _runtime_settings:
        return _runtime_settings[name]
    return os.getenv(name, default)

# Threshold, interval and cooldown (tweakable from Telegram; see telegram_menu.py)
THRESHOLD_PERCENT = float(_get_setting("THRESHOLD_PERCENT", "0.5"))
THRESHOLD_ABSOLUTE_COP = float(_get_setting("THRESHOLD_ABSOLUTE_COP", "25.0"))
CHECK_INTERVAL_SECONDS = int(_get_setting("CHECK_INTERVAL_SECONDS", "300"))
NOTIFICATION_COOLDOWN_MINUTES = int(_get_setting("NOTIFICATION_COOLDOWN_MINUTES", "15"))

def save_setting(name: str, value) -> None:
    """Persist a runtime-tweakable setting and apply it immediately in this process."""
    _runtime_settings[name] = value
    globals()[name] = value
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(_runtime_settings, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to save runtime settings to {SETTINGS_FILE}: {e}")
