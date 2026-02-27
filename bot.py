"""
Telegram bot for UCLA Seat Tracker.

Users interact via commands and inline buttons to search courses,
track sections, and receive notifications when seats open.
A background polling loop checks UCLA SOC periodically.
"""

import asyncio
import logging
import os

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)
from telegram.constants import ParseMode

import scraper
import tracker as tracker_mod

log = logging.getLogger(__name__)

TERM = os.getenv("UCLA_TERM", "25S")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "120"))


def create_bot(token: str, trk: tracker_mod.Tracker):
    """Build and return a configured Application (not yet running)."""
    app = Application.builder().token(token).build()

    # Stash the tracker on bot_data so handlers can access it
    app.bot_data["tracker"] = trk
    app.bot_data["term"] = TERM
    # Cache subject areas so we only fetch once
    app.bot_data["subject_cache"] = {}

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_start))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("track", cmd_track))
    app.add_handler(CommandHandler("sections", cmd_sections))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("untrack", cmd_untrack))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CallbackQueryHandler(cb_track_section, pattern=r"^track:"))
    app.add_handler(CallbackQueryHandler(cb_track_all, pattern=r"^trackall:"))
    app.add_handler(CallbackQueryHandler(cb_untrack_section, pattern=r"^untrack:"))

    return app


# ──────────────────── Commands ────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "*UCLA Seat Tracker*\n\n"
        "I monitor UCLA classes and notify you when seats open\\.\n\n"
        "*Commands:*\n"
        "/search `SUBJECT` \\- list courses \\(e\\.g\\. `/search COM SCI`\\)\n"
        "/sections `SUBJECT NUMBER` \\- show sections with enrollment\n"
        "/track `SUBJECT NUMBER` \\- track all sections of a course\n"
        "/list \\- show what you're tracking\n"
        "/untrack `SECTION_ID` \\- stop tracking a section\n"
        "/stop \\- stop tracking everything\n\n"
        f"Current term: *{ctx.bot_data['term']}*"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_search(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("Usage: /search COM SCI")
        return

    subject = " ".join(ctx.args).upper()
    term = ctx.bot_data["term"]

    await update.message.reply_text(f"Searching for {subject} courses...")

    try:
        courses = scraper.get_courses(term, subject)
    except Exception as e:
        await update.message.reply_text(f"Error fetching courses: {e}")
        return

    if not courses:
        await update.message.reply_text(f"No courses found for {subject} in term {term}.")
        return

    lines = [f"*{subject} courses \\({term}\\):*\n"]
    for c in courses[:40]:
        num = _escape_md(c["number"])
        title = _escape_md(c["title"])
        lines.append(f"• `{num}` \\- {title}")

    if len(courses) > 40:
        lines.append(f"\n_\\.\\.\\.and {len(courses) - 40} more_")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_sections(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if len(ctx.args) < 2:
        await update.message.reply_text("Usage: /sections COM SCI 131")
        return

    subject, number = _parse_course_args(ctx.args)
    term = ctx.bot_data["term"]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]

    await update.message.reply_text(f"Fetching sections for {subject} {number}...")

    course, sections = await _fetch_course_sections(term, subject, number)
    if course is None:
        await update.message.reply_text(f"Could not find {subject} {number} in term {term}.")
        return

    if not sections:
        await update.message.reply_text("No sections found for this course.")
        return

    lines = [f"*{_escape_md(subject)} {_escape_md(number)} sections:*\n"]
    buttons = []
    for s in sections:
        status_icon = {"Open": "🟢", "Closed": "🔴", "Waitlist": "🟡"}.get(s["status"], "⚪")
        line = (
            f"{status_icon} {_escape_md(s['type'])} {_escape_md(s['number'])} "
            f"\\| {_escape_md(s['status'])} "
            f"\\({s['enrolled']}/{s['capacity']}\\) "
            f"\\| {_escape_md(s['days'])} {_escape_md(s['time'])}"
        )
        lines.append(line)

        label = f"{'✓ ' if trk.is_tracking(s['section_id']) else ''}Track {s['type']} {s['number']}"
        buttons.append([InlineKeyboardButton(
            label,
            callback_data=f"track:{s['section_id']}:{subject}:{number}",
        )])

    buttons.insert(0, [InlineKeyboardButton(
        "Track ALL sections",
        callback_data=f"trackall:{subject}:{number}",
    )])

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def cmd_track(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if len(ctx.args) < 2:
        await update.message.reply_text("Usage: /track COM SCI 131")
        return

    subject, number = _parse_course_args(ctx.args)
    term = ctx.bot_data["term"]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]

    await update.message.reply_text(f"Fetching {subject} {number} to set up tracking...")

    course, sections = await _fetch_course_sections(term, subject, number)
    if course is None:
        await update.message.reply_text(f"Could not find {subject} {number} in term {term}.")
        return

    if not sections:
        await update.message.reply_text("No sections found for this course.")
        return

    label = f"{subject} {number}"
    added = trk.add_sections(sections, label, course["model"])

    if added:
        names = ", ".join(f"{s.type} {s.number}" for s in added)
        await update.message.reply_text(
            f"Now tracking {len(added)} sections of {label}:\n{names}\n\n"
            f"I'll check every {POLL_INTERVAL}s and notify you when seats open."
        )
    else:
        await update.message.reply_text(f"All sections of {label} are already being tracked.")


async def cmd_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]
    tracked = trk.list_tracked()

    if not tracked:
        await update.message.reply_text("Not tracking anything. Use /track or /sections to start.")
        return

    lines = ["*Currently tracking:*\n"]
    for s in tracked:
        status_icon = {"Open": "🟢", "Closed": "🔴", "Waitlist": "🟡"}.get(s.last_status, "⚪")
        line = (
            f"{status_icon} {_escape_md(s.course_label)} "
            f"{_escape_md(s.type)} {_escape_md(s.number)} "
            f"\\| {_escape_md(s.last_status)} "
            f"\\| {_escape_md(s.days)} {_escape_md(s.time)}"
            f"\n   ID: `{s.section_id}`"
        )
        lines.append(line)

    lines.append(f"\nUse /untrack `ID` to remove one, or /stop to clear all\\.")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_untrack(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("Usage: /untrack SECTION_ID")
        return

    sid = ctx.args[0]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]
    if trk.remove(sid):
        await update.message.reply_text(f"Stopped tracking section {sid}.")
    else:
        await update.message.reply_text(f"Section {sid} was not being tracked.")


async def cmd_stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]
    count = len(trk.sections)
    trk.clear()
    await update.message.reply_text(f"Cleared {count} tracked sections. All tracking stopped.")


# ──────────────────── Callback Queries (Inline Buttons) ────────────────────

async def cb_track_section(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    if len(parts) < 4:
        return

    _, section_id, subject, number = parts[0], parts[1], parts[2], parts[3]
    term = ctx.bot_data["term"]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]

    if trk.is_tracking(section_id):
        await query.edit_message_text(f"Section {section_id} is already being tracked.")
        return

    course, sections = await _fetch_course_sections(term, subject, number)
    if not course or not sections:
        await query.edit_message_text("Could not fetch section data.")
        return

    target = [s for s in sections if s["section_id"] == section_id]
    if not target:
        await query.edit_message_text(f"Section {section_id} not found.")
        return

    label = f"{subject} {number}"
    added = trk.add_sections(target, label, course["model"])
    if added:
        s = added[0]
        await query.edit_message_text(
            f"Now tracking {label} {s.type} {s.number} (ID: {section_id}).\n"
            f"I'll notify you when a seat opens."
        )
    else:
        await query.edit_message_text("Already tracking this section.")


async def cb_track_all(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":", 2)
    if len(parts) < 3:
        return

    subject, number = parts[1], parts[2]
    term = ctx.bot_data["term"]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]

    course, sections = await _fetch_course_sections(term, subject, number)
    if not course or not sections:
        await query.edit_message_text("Could not fetch section data.")
        return

    label = f"{subject} {number}"
    added = trk.add_sections(sections, label, course["model"])
    if added:
        await query.edit_message_text(
            f"Now tracking all {len(added)} sections of {label}.\n"
            f"I'll notify you when seats open."
        )
    else:
        await query.edit_message_text(f"All sections of {label} are already tracked.")


async def cb_untrack_section(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    sid = query.data.split(":", 1)[1]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]
    trk.remove(sid)
    await query.edit_message_text(f"Stopped tracking section {sid}.")


# ──────────────────── Background Polling ────────────────────

async def poll_loop(app: Application):
    """Background task: periodically check tracked sections for open seats."""
    trk: tracker_mod.Tracker = app.bot_data["tracker"]
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not chat_id:
        log.warning("TELEGRAM_CHAT_ID not set; notifications will not be sent.")
        return

    chat_id = int(chat_id)
    log.info("Polling loop started (interval=%ds, chat_id=%d)", POLL_INTERVAL, chat_id)

    while True:
        await asyncio.sleep(POLL_INTERVAL)
        try:
            alerts = await asyncio.to_thread(trk.check)
        except Exception as e:
            log.error("Error during poll check: %s", e)
            continue

        for alert in alerts:
            s = alert.section
            msg = (
                f"🚨 *SEAT OPEN*: {_escape_md(s.course_label)} "
                f"\\- {_escape_md(s.type)} {_escape_md(s.number)}\n\n"
                f"Status: {_escape_md(alert.old_status)} → *{_escape_md(alert.new_status)}*\n"
                f"Enrolled: {alert.enrolled}/{alert.capacity} "
                f"\\({alert.spots_left} spots left\\)\n"
                f"Days: {_escape_md(s.days)} \\| Time: {_escape_md(s.time)}\n"
                f"Instructor: {_escape_md(s.instructor)}\n"
                f"Section ID: `{s.section_id}`"
            )
            try:
                await app.bot.send_message(
                    chat_id=chat_id,
                    text=msg,
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
            except Exception as e:
                log.error("Failed to send alert: %s", e)


# ──────────────────── Helpers ────────────────────

def _parse_course_args(args: list[str]) -> tuple[str, str]:
    """
    Parse command arguments into (subject_code, course_number).
    Handles multi-word subjects like 'COM SCI 131' -> ('COM SCI', '131').
    """
    # The last arg is the course number; everything before is the subject
    number = args[-1].upper()
    subject = " ".join(args[:-1]).upper()
    return subject, number


async def _fetch_course_sections(term, subject, number):
    """
    Find a specific course by subject + number, then fetch its sections.
    Returns (course_dict, sections_list) or (None, []).
    Runs blocking scraper calls in a thread.
    """
    def _blocking():
        courses = scraper.get_courses(term, subject)
        for c in courses:
            if c["number"].strip() == number.strip():
                sections = scraper.get_sections(c["model"])
                return c, sections
        return None, []

    return await asyncio.to_thread(_blocking)


_MD_ESCAPE_CHARS = r"_*[]()~`>#+-=|{}.!\\"

def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    result = []
    for ch in str(text):
        if ch in _MD_ESCAPE_CHARS:
            result.append("\\")
        result.append(ch)
    return "".join(result)
