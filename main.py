"""
Entry point for UCLA Seat Tracker.

Loads config, initializes the tracker, starts the Telegram bot
and the background polling loop.
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

import scraper
import tracker as tracker_mod
import bot as bot_mod

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("main")

CONFIG_FILE = Path(__file__).parent / "config.json"


def load_config_courses(trk: tracker_mod.Tracker, term: str):
    """
    If config.json exists, pre-load courses into the tracker.
    This lets users configure tracking without Telegram interaction.
    """
    if not CONFIG_FILE.exists():
        return

    try:
        config = json.loads(CONFIG_FILE.read_text())
    except json.JSONDecodeError as e:
        log.error("Invalid config.json: %s", e)
        return

    config_term = config.get("term", term)
    courses_cfg = config.get("courses", [])

    for entry in courses_cfg:
        subject = entry.get("subject", "").upper()
        number = entry.get("number", "").strip()
        section_filter = entry.get("sections", [])

        if not subject or not number:
            continue

        log.info("Config: loading %s %s...", subject, number)
        try:
            courses = scraper.get_courses(config_term, subject)
        except Exception as e:
            log.error("Failed to fetch courses for %s: %s", subject, e)
            continue

        course = None
        for c in courses:
            if c["number"].strip() == number:
                course = c
                break

        if not course:
            log.warning("Course %s %s not found in term %s", subject, number, config_term)
            continue

        try:
            sections = scraper.get_sections(course["model"])
        except Exception as e:
            log.error("Failed to fetch sections for %s %s: %s", subject, number, e)
            continue

        if section_filter:
            # Filter to only matching sections (e.g. "Dis 1A", "Lec 1")
            filtered = []
            for sec in sections:
                sec_label = f"{sec['type']} {sec['number']}"
                if sec_label in section_filter:
                    filtered.append(sec)
            sections = filtered

        label = f"{subject} {number}"
        added = trk.add_sections(sections, label, course["model"])
        log.info("Config: tracking %d sections of %s", len(added), label)


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        log.error(
            "TELEGRAM_BOT_TOKEN not set. "
            "Create a bot via @BotFather on Telegram and put the token in .env"
        )
        sys.exit(1)

    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not chat_id:
        log.warning(
            "TELEGRAM_CHAT_ID not set. The bot will work for commands but "
            "won't send proactive notifications. Set it in .env to enable alerts."
        )

    trk = tracker_mod.Tracker()

    term = os.getenv("UCLA_TERM", "25S")
    load_config_courses(trk, term)

    app = bot_mod.create_bot(token, trk)

    # Start the background polling loop alongside the bot
    async def post_init(application):
        application.create_task(bot_mod.poll_loop(application))

    app.post_init = post_init

    log.info("Starting UCLA Seat Tracker bot (term=%s, poll=%ss)...", term, os.getenv("POLL_INTERVAL", "120"))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
