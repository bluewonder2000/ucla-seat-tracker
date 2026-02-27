# UCLA Seat Tracker

Monitor UCLA course sections for open seats and get instant Telegram notifications when a spot opens up.

This is a single-user tool you run on your own machine. It scrapes UCLA's public [Schedule of Classes](https://sa.ucla.edu/ro/Public/SOC) and sends you a Telegram message when a tracked section goes from Closed/Waitlist to Open.

## How It Works

1. **Scraping** -- The tool hits the same public UCLA SOC pages that students use to browse courses. No login or special API access required.
2. **Polling** -- Every 2 minutes (configurable), it re-checks enrollment for your tracked sections.
3. **Notifications** -- When a section gains open seats, you get an instant Telegram message with the details.

## Setup

### 1. Prerequisites

- Python 3.10+
- A Telegram account

### 2. Create a Telegram Bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot` and follow the prompts to create a bot
3. Copy the **bot token** (looks like `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`)

### 3. Get Your Chat ID

1. Search for **@userinfobot** on Telegram and start it
2. It will reply with your **chat ID** (a number like `987654321`)

### 4. Install

```bash
git clone https://github.com/YOUR_USERNAME/ucla-seat-tracker.git
cd ucla-seat-tracker
pip install -r requirements.txt
```

### 5. Configure

Copy the example env file and fill in your values:

```bash
cp .env.example .env
```

Edit `.env`:

```
TELEGRAM_BOT_TOKEN=your-bot-token-here
TELEGRAM_CHAT_ID=your-chat-id-here
UCLA_TERM=25S
POLL_INTERVAL=120
```

**Term codes:** `25S` = Spring 2025, `25F` = Fall 2025, `26W` = Winter 2026, `26S` = Spring 2026

### 6. Run

```bash
python main.py
```

The bot starts and listens for your commands on Telegram.

## Usage (Telegram Commands)

| Command | What it does |
|---|---|
| `/start` | Show help |
| `/search COM SCI` | List all Computer Science courses |
| `/sections COM SCI 131` | Show all sections of CS 131 with enrollment status and track buttons |
| `/track COM SCI 131` | Track ALL sections of CS 131 |
| `/list` | See everything you're tracking |
| `/untrack 187336200` | Stop tracking a specific section (by ID) |
| `/stop` | Clear all tracking |

### Smart Defaults

- `/track COM SCI 131` with no filter tracks every lecture, discussion, and lab.
- Use `/sections COM SCI 131` to see individual sections and pick specific ones via inline buttons.

## Config File (Optional)

If you prefer to pre-configure tracking without using Telegram commands, create a `config.json`:

```bash
cp config.json.example config.json
```

Edit it to list the courses you want to track:

```json
{
  "term": "25S",
  "courses": [
    {"subject": "COM SCI", "number": "131"},
    {"subject": "MATH", "number": "33A", "sections": ["Dis 1A", "Dis 1B"]}
  ]
}
```

- Omit `"sections"` to track everything for a course.
- Include `"sections"` with specific labels (e.g. `"Lec 1"`, `"Dis 1A"`) to track only those.

The config is loaded on startup. You can still add/remove via Telegram commands while running.

## How Notifications Look

When a seat opens, you'll get a message like:

```
SEAT OPEN: COM SCI 131 - Lec 001

Status: Closed -> Open
Enrolled: 126/138 (12 spots left)
Days: TR | Time: 4pm-5:50pm
Instructor: Eggert, P.R.
Section ID: 187336200
```

## Files

| File | Purpose |
|---|---|
| `main.py` | Entry point: loads config, starts bot + polling loop |
| `bot.py` | Telegram bot commands, inline buttons, background polling |
| `tracker.py` | Tracking state, change detection, JSON persistence |
| `scraper.py` | UCLA SOC scraping (subject areas, courses, sections) |
| `tracked.json` | Auto-generated: persists your tracked sections across restarts |

## Rate Limiting

UCLA's public SOC data updates about once per hour. The default poll interval is 2 minutes, which is frequent enough to catch changes quickly without hammering the server. A 1-second delay is added between individual HTTP requests.

## Limitations

- UCLA occasionally changes their SOC page structure. If scraping breaks, the HTML parsing in `scraper.py` may need updating.
- This is a personal-use tool, not a service. You run your own instance.
- Notifications require both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to be set.

## License

MIT
