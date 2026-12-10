# 💵 USD to COP Telegram Tracker Bot

An automated Python bot that monitors real-time US Dollar to Colombian Peso (USD/COP) exchange rates and sends instant Telegram alerts whenever significant fluctuations occur.

---

## Project structure

```text
app/
├── main.py              # Entry point and scheduling
├── config.py            # Configuration and data paths
├── rates/               # Rate fetching and tracking
├── telegram/            # Commands and notifications
└── users/               # Access, settings, and invitations
tests/                   # Automated tests
data/                    # Local runtime data (not committed)
```

Run the tests from the project folder with `python -m unittest discover -v`.

---

## ✨ Features

- **3-Index Tracking Engine**:
  - 📊 **FX Market (Primary)**: Real-time intraday market rates from Yahoo Finance (`COP=X`).
  - 🏦 **Spot Rate**: Global interbank benchmark from `open.er-api.com`.
  - 🏛 **Official TRM**: Government reference rate from Colombia's Superfinanciera (`datos.gov.co`).
- **Provider-aware alerts**: Backup rates are cached to match their update cadence; a provider switch resets the comparison baseline to avoid false alerts from rate differences between sources.
- **Smart Significant Change Detection**:
  - Triggers on live FX market moves with automatic fallback to Spot or TRM if any service is down.
  - Customizable percentage change threshold (default: `±0.5%`).
  - Customizable absolute COP threshold (default: `±25 COP`).
  - Intraday high/low tracking and change against daily open rate.
- **Rich Telegram Alerts**: Each alert displays the primary change along with a side-by-side snapshot of all 3 indices.
- **Cooldown Protection**: Prevents duplicate alert spam if rates oscillate around a threshold.
- **Delivery-aware alert baseline**: Advances the alert baseline only after Telegram confirms the alert was sent, so failed sends can be retried.
- **In-Chat Settings Menu**: Tweak thresholds, interval, and cooldown live from Telegram with `/settings`.
- **Built-in Setup Helpers**:
  - Automatically detect your Telegram Chat ID using `python -m app.main --get-chat-id`.
  - One-click connection test with `python -m app.main --test`.
- **Zero Heavy Dependencies**: Uses standard Python 3.8+ library. Works instantly without complex package setup.
- **Persistence**: Remembers baseline rates and history in `data/state.json` and `data/history.jsonl`.
- **Bounded storage**: Keeps up to 200 MB of recent rate history and configures Docker to retain up to ten 5 MB console log files, for a combined cap below 250 MB.

---

## 🚀 Quick Setup Guide

### 1. Create a Telegram Bot
1. Open Telegram and search for **[@BotFather](https://t.me/BotFather)**.
2. Send `/newbot` and follow the prompts to choose a bot name and username (ending in `bot`, e.g. `MyUsdCopBot`).
3. Copy the **HTTP API Token** provided by BotFather (looks like `123456789:ABCdefGhIJKlmNoPQRstUVwxYZ`).

### 2. Configure Environment (`.env`)
In the project directory `usd-cop-tracker`:
1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Open `.env` and paste your `TELEGRAM_BOT_TOKEN`:
   ```env
   TELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRstUVwxYZ
   ```

### 3. Get Your Telegram Chat ID
1. Open your new bot in Telegram and click **START** or send it any message (e.g. "hello").
2. Run:
   ```powershell
   python -m app.main --get-chat-id
   ```
3. The script will print your numeric Chat ID.
4. Add it to your `.env`:
   ```env
   TELEGRAM_CHAT_ID=123456789
   ```

### 4. Verify Connection
Run a test notification:
```powershell
python -m app.main --test
```
You will receive a confirmation message in your Telegram chat!

---

## 🐳 Running with Docker

Configuration is read from a `.env` file.

### 1. Create your `.env`
Copy the example and edit it with your bot token and chat ID:
```bash
cp .env.example .env
```

### 2. Build & Run
```bash
bash run.sh
```
The script builds the image, starts the container in the background (`--restart unless-stopped`), mounts `./data` for persistence, and passes `.env` into the container. Re-running it rebuilds and replaces any existing container.

### Check Logs
```bash
docker logs -f usd-cop-tracker
```

### Stop and Remove the Container
```bash
docker stop usd-cop-tracker
docker rm usd-cop-tracker
```

For one-off commands (`--test`, `--once`, `--get-chat-id`), run `python -m app.main ...` directly — see below.

---

## ⚙️ Telegram Settings Menu

### Private access and invitations

Set `TELEGRAM_CHAT_ID` to the owner's **private** Telegram chat ID. On first startup the owner retains the existing settings and state. Each user has their own thresholds, cooldown, alert baseline, and check interval. Invited users can choose intervals of at least 30 minutes; the owner can choose any positive number of seconds. The bot fetches rates once for users whose checks are due at the same time.

In your private chat with the bot, send `/invite` to generate a single-use link valid for 24 hours. Send `/invites` to see pending invitations and people who have joined. Use `/revoke` followed by the displayed ID, such as `/revoke I1` for an unused link or `/revoke U123456` for an existing user. Revoked users stop receiving alerts and cannot reuse their old link. Invitees open the link and press Start. Only invited private chats can use the bot. Invitations and user settings persist in `data/users.sqlite3`; keep that file and your existing `data` directory when upgrading. Do not run two copies of this bot with the same Telegram token.

### Telegram commands

Use these commands in a private chat with the bot:

| Command | Who can use it | What it does |
|---|---|---|
| `/start` | Owner and invited users | Opens the settings menu. New users can also accept an invitation by opening its link and pressing Start. |
| `/settings` or `/menu` | Owner and invited users | Opens your personal alert settings. |
| `/cancel` | Owner and invited users | Cancels the setting change currently in progress. |
| `/invite` | Owner only | Creates a single-use invitation link that expires after 24 hours. |
| `/invites` | Owner only | Lists pending invitation links and people with access, along with their IDs. |
| `/revoke I1` | Owner only | Revokes a pending invitation; replace `I1` with the ID shown by `/invites`. |
| `/revoke U123456` | Owner only | Removes an existing user's access; replace `U123456` with the ID shown by `/invites`. |

Once the bot is running, send `/settings` to it in Telegram to open an interactive menu. It shows the current values; tap a setting, then reply with the new value:

| Setting | Description |
|---|---|
| `Threshold %` | Alert if the rate moves by ±X% or more |
| `Threshold COP` | Alert if the rate moves by ±X COP or more (`0` disables) |
| `Check interval (min)` | How often the bot checks prices, in minutes |
| `Cooldown (min)` | Minimum wait between alerts |

Changes are saved per user in `data/users.sqlite3`, so they survive restarts and override defaults from `.env`. Interval changes take effect on the next scheduling check.

---

## 🏃 Running Without Docker (Direct Python)

### Continuous Monitoring Loop
To keep the bot running and checking prices every 5 minutes (default):
```powershell
python -m app.main
```

### Options & Flags
| Command | Description |
|---|---|
| `python -m app.main` | Runs continuous monitoring loop |
| `python -m app.main --interval 600` | Runs monitor checking every 600 seconds (10 min) |
| `python -m app.main --once` | Performs a single price check and exits (ideal for Windows Task Scheduler / cron) |
| `python -m app.main --test` | Sends a test message to your Telegram |
| `python -m app.main --get-chat-id` | Detects chat IDs from incoming messages |

---

## ⚙️ Configuration Options (`.env`)

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | - | Bot API token from @BotFather |
| `TELEGRAM_CHAT_ID` | - | Owner's private Telegram chat ID |
| `THRESHOLD_PERCENT` | `0.5` | Alert if rate moves by ±0.5% or more |
| `THRESHOLD_ABSOLUTE_COP` | `25.0` | Alert if rate moves by ±25 COP or more (set to `0` to disable) |
| `CHECK_INTERVAL_SECONDS` | `300` | How often the bot checks prices in continuous mode (300 = 5 min) |
| `NOTIFICATION_COOLDOWN_MINUTES` | `15` | Minimum wait between alerts unless move is 2x larger |

> 💡 Users can change these values in Telegram with `/settings`; their settings are saved in `data/users.sqlite3`. The environment variable interval is in seconds, while the Telegram menu uses minutes.

---

## 📱 Sample Telegram Alert

```
🔺 USD/COP Significant Increase

💵 Current Rate: $4,150.00 COP
📊 Change: +1.20% (+$49.00 COP)
⏱ Previous Notified: $4,101.00 COP
📅 Intraday vs Open: +0.85% ($4,115.00)
📈 Today's Range: $4,098.50 - $4,152.00 COP
🏛 Official TRM: $4,145.20 COP

🕒 2026-10-23 10:30:15
```

---

## 🪟 Running in the Background (Windows)

To run the bot in the background on Windows without keeping a command prompt open:

### Option A: Using pythonw (Background Process)
```powershell
Start-Process pythonw -ArgumentList "-m", "app.main" -WorkingDirectory (Get-Location).Path
```

### Option B: Windows Task Scheduler
You can set up Windows Task Scheduler to run `python -m app.main --once` every 5 or 15 minutes:
1. Open **Task Scheduler** in Windows.
2. Create Basic Task -> Trigger: Daily / Repeat task every 5 minutes.
3. Action: Start a program -> Program: `python.exe`, Arguments: `-m app.main --once`, Start in: the project folder.
