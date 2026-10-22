# 💵 USD to COP Telegram Tracker Bot

An automated Python bot that monitors real-time US Dollar to Colombian Peso (USD/COP) exchange rates and sends instant Telegram alerts whenever significant fluctuations occur.

---

## ✨ Features

- **3-Index Tracking Engine**:
  - 📊 **FX Market (Primary)**: Real-time intraday market rates from Yahoo Finance (`COP=X`).
  - 🏦 **Spot Rate**: Global interbank benchmark from `open.er-api.com`.
  - 🏛 **Official TRM**: Government reference rate from Colombia's Superfinanciera (`datos.gov.co`).
- **Smart Significant Change Detection**:
  - Triggers on live FX market moves with automatic fallback to Spot or TRM if any service is down.
  - Customizable percentage change threshold (default: `±0.5%`).
  - Customizable absolute COP threshold (default: `±25 COP`).
  - Intraday high/low tracking and change against daily open rate.
- **Rich Telegram Alerts**: Each alert displays the primary change along with a side-by-side snapshot of all 3 indices.
- **Cooldown Protection**: Prevents duplicate alert spam if rates oscillate around a threshold.
- **Built-in Setup Helpers**:
  - Automatically detect your Telegram Chat ID using `python main.py --get-chat-id`.
  - One-click connection test with `python main.py --test`.
- **Zero Heavy Dependencies**: Uses standard Python 3.8+ library. Works instantly without complex package setup.
- **Persistence**: Remembers baseline rates and history in `data/state.json` and `data/history.jsonl`.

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
   python main.py --get-chat-id
   ```
3. The script will print your numeric Chat ID.
4. Add it to your `.env`:
   ```env
   TELEGRAM_CHAT_ID=123456789
   ```

### 4. Verify Connection
Run a test notification:
```powershell
python main.py --test
```
You will receive a confirmation message in your Telegram chat!

---

## 🐳 Running with Docker

### 1. Build the Docker Image
```powershell
docker build -t usd-cop-tracker .
```

### 2. Run the Container (Background Daemon)
Run the bot with your `.env` file and mount the `data` directory to persist state:
```powershell
docker run -d `
  --name usd-cop-tracker `
  --restart unless-stopped `
  --env-file .env `
  -v "${PWD}/data:/app/data" `
  usd-cop-tracker
```
*(On Linux/macOS, use `-v "$(pwd)/data:/app/data"`)*

### 3. Check Live Logs
```powershell
docker logs -f usd-cop-tracker
```

### 4. Stop and Remove the Container
```powershell
docker stop usd-cop-tracker
docker rm usd-cop-tracker
```

### 5. Run Utility Commands in Docker
- **Test connection**:
  ```powershell
  docker run --rm --env-file .env usd-cop-tracker python main.py --test
  ```
- **Discover Chat ID**:
  ```powershell
  docker run --rm --env-file .env usd-cop-tracker python main.py --get-chat-id
  ```
- **Single check and exit**:
  ```powershell
  docker run --rm --env-file .env -v "${PWD}/data:/app/data" usd-cop-tracker python main.py --once
  ```

---

## 🏃 Running Without Docker (Direct Python)

### Continuous Monitoring Loop
To keep the bot running and checking prices every 5 minutes (default):
```powershell
python main.py
```

### Options & Flags
| Command | Description |
|---|---|
| `python main.py` | Runs continuous monitoring loop |
| `python main.py --interval 600` | Runs monitor checking every 600 seconds (10 min) |
| `python main.py --once` | Performs a single price check and exits (ideal for Windows Task Scheduler / cron) |
| `python main.py --test` | Sends a test message to your Telegram |
| `python main.py --get-chat-id` | Detects chat IDs from incoming messages |

---

## ⚙️ Configuration Options (`.env`)

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | - | Bot API token from @BotFather |
| `TELEGRAM_CHAT_ID` | - | Your personal chat ID or group/channel ID |
| `THRESHOLD_PERCENT` | `0.5` | Alert if rate moves by ±0.5% or more |
| `THRESHOLD_ABSOLUTE_COP` | `25.0` | Alert if rate moves by ±25 COP or more (set to `0` to disable) |
| `CHECK_INTERVAL_SECONDS` | `300` | How often the bot checks prices in continuous mode (300 = 5 min) |
| `NOTIFICATION_COOLDOWN_MINUTES` | `15` | Minimum wait between alerts unless move is 2x larger |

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
Start-Process pythonw -ArgumentList "main.py" -WorkingDirectory "C:\Users\Elius\.gemini\antigravity\scratch\usd-cop-tracker"
```

### Option B: Windows Task Scheduler
You can set up Windows Task Scheduler to run `python main.py --once` every 5 or 15 minutes:
1. Open **Task Scheduler** in Windows.
2. Create Basic Task -> Trigger: Daily / Repeat task every 5 minutes.
3. Action: Start a program -> Program: `python.exe`, Arguments: `main.py --once`, Start in: `C:\Users\Elius\.gemini\antigravity\scratch\usd-cop-tracker`.
