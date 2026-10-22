import os
from pathlib import Path

# Base directory of the project
BASE_DIR = Path(__file__).resolve().parent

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

# Threshold Settings
# Notify if rate changes by at least this percentage compared to last notified rate
THRESHOLD_PERCENT = float(os.getenv("THRESHOLD_PERCENT", "0.5"))

# Optional: Also notify if absolute change in COP is at least this amount
# Set to 0 to disable absolute change check
THRESHOLD_ABSOLUTE_COP = float(os.getenv("THRESHOLD_ABSOLUTE_COP", "25.0"))

# Check interval in seconds (default: 300 = 5 minutes)
CHECK_INTERVAL_SECONDS = int(os.getenv("CHECK_INTERVAL_SECONDS", "300"))

# Cooldown between notifications in minutes (prevents spam if oscillating near a threshold)
NOTIFICATION_COOLDOWN_MINUTES = int(os.getenv("NOTIFICATION_COOLDOWN_MINUTES", "15"))

# Data directory
DATA_DIR = BASE_DIR / "data"
STATE_FILE = DATA_DIR / "state.json"
HISTORY_FILE = DATA_DIR / "history.jsonl"
