"""
Telegram bot for UCLA Seat Tracker.

Users interact via commands and inline buttons to search courses,
track sections, and receive notifications when seats open.
A background polling loop checks UCLA SOC periodically.

New commands:
  /casb [category]  – Browse CaSB upper-division course catalog by category
  /bruinwalk SUBJ # – Professor ratings and grade distribution from BruinWalk
  /search now paginates (10 per page) with a "Show More" inline button
"""

import asyncio
import difflib
import logging
import os
import re as _re

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)
from telegram.constants import ParseMode

import scraper
import tracker as tracker_mod
import casb_courses as casb_mod
import bruinwalk as bw_mod

log = logging.getLogger(__name__)

TERM = os.getenv("UCLA_TERM", "26S")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "60"))

# Number of search results shown per page
SEARCH_PAGE_SIZE = 10


def create_bot(token: str, trk: tracker_mod.Tracker):
    """Build and return a configured Application (not yet running)."""
    app = Application.builder().token(token).build()

    app.bot_data["tracker"]       = trk
    app.bot_data["term"]          = TERM
    app.bot_data["subject_cache"] = {}
    # search_cache[str(user_id)] = {"subject": ..., "courses": [...]}
    app.bot_data["search_cache"]  = {}
    # subjects_list is fetched once and cached here
    app.bot_data["subjects_list"] = None

    app.add_handler(CommandHandler("start",      cmd_start))
    app.add_handler(CommandHandler("help",       cmd_start))
    app.add_handler(CommandHandler("search",     cmd_search))
    app.add_handler(CommandHandler("track",      cmd_track))
    app.add_handler(CommandHandler("sections",   cmd_sections))
    app.add_handler(CommandHandler("list",       cmd_list))
    app.add_handler(CommandHandler("untrack",    cmd_untrack))
    app.add_handler(CommandHandler("stop",       cmd_stop))
    app.add_handler(CommandHandler("casb",       cmd_casb))
    app.add_handler(CommandHandler("bruinwalk",  cmd_bruinwalk))
    app.add_handler(CommandHandler("subjects",   cmd_subjects))

    # Inline button callbacks
    app.add_handler(CallbackQueryHandler(cb_track_section,   pattern=r"^track:"))
    app.add_handler(CallbackQueryHandler(cb_track_all,       pattern=r"^trackall:"))
    app.add_handler(CallbackQueryHandler(cb_untrack_section, pattern=r"^untrack:"))
    app.add_handler(CallbackQueryHandler(cb_search_more,     pattern=r"^search_more:"))
    app.add_handler(CallbackQueryHandler(cb_casb_category,   pattern=r"^casb_cat:"))
    app.add_handler(CallbackQueryHandler(cb_casb_back,       pattern=r"^casb_back$"))
    app.add_handler(CallbackQueryHandler(cb_search_subject,  pattern=r"^search_subj:"))

    return app


# ──────────────────────────────────────────────────────────────────────────────
# Commands
# ──────────────────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "*UCLA Seat Tracker*\n\n"
        "I monitor UCLA classes and notify you when seats open\\.\n\n"
        "*Find the right subject code:*\n"
        "/subjects \\- list all UCLA subject areas\n"
        "/subjects `QUERY` \\- search \\(e\\.g\\. `/subjects physics`\\)\n\n"
        "*General commands:*\n"
        "/search `SUBJECT` \\- list courses \\(fuzzy\\-matches subject names\\)\n"
        "  e\\.g\\. `/search computer science` or `/search COM SCI`\n"
        "/sections `SUBJECT NUMBER` \\- show sections with enrollment\n"
        "/track `SUBJECT NUMBER` \\- track all sections of a course\n"
        "/list \\- show what you're tracking\n"
        "/untrack `ID` \\- stop tracking a section\n"
        "/stop \\- stop tracking everything\n\n"
        "*CaSB upper\\-division catalog:*\n"
        "/casb \\- browse CaSB UD course categories\n"
        "/casb `core` \\| `bioinformatics` \\| `datascience` \\| `dynamical` \\| `lifesci`\n\n"
        "*BruinWalk ratings:*\n"
        "/bruinwalk `SUBJECT NUMBER` \\- professor ratings & grade distribution\n"
        "  e\\.g\\. `/bruinwalk COM SCI 131`\n\n"
        f"Current term: *{ctx.bot_data['term']}*"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2)


# ── /search ───────────────────────────────────────────────────────────────────

async def cmd_search(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text(
            "Usage: /search SUBJECT\n"
            "You can use the official code (COM SCI) or plain words (computer science).\n"
            "Use /subjects to look up any department's exact code."
        )
        return

    raw     = " ".join(ctx.args)
    subject = raw.upper()
    term    = ctx.bot_data["term"]
    user_id = str(update.effective_user.id)

    await update.message.reply_text(f"Searching for {subject} courses…")

    try:
        courses = await asyncio.to_thread(scraper.get_courses, term, subject)
    except Exception as e:
        await update.message.reply_text(f"Error fetching courses: {e}")
        return

    if courses:
        ctx.bot_data["search_cache"][user_id] = {"subject": subject, "courses": courses}
        await _send_search_page(update, ctx, user_id, page=0, edit=False)
        return

    # ── No results: try fuzzy subject matching ────────────────────────────────
    subjects = await _get_subjects(ctx)
    if not subjects:
        await update.message.reply_text(
            f"No courses found for *{subject}* in term {term}\\.\n"
            "Could not load subject list to suggest alternatives\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    matches = _fuzzy_match_subject(raw, subjects)
    if not matches:
        await update.message.reply_text(
            f"No courses found for *{_escape_md(subject)}* and no similar subjects found\\.\n"
            "Try /subjects to browse all department codes\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    if len(matches) == 1:
        # Single best match → auto-correct and search
        best = matches[0]
        corrected = best["value"]
        await update.message.reply_text(
            f"No results for *{_escape_md(subject)}*\\.\n"
            f"Auto\\-correcting to *{_escape_md(corrected)}* "
            f"\\({_escape_md(best['label'])}\\)…",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        try:
            courses = await asyncio.to_thread(scraper.get_courses, term, corrected)
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")
            return
        if not courses:
            await update.message.reply_text(f"No courses found for {corrected} either.")
            return
        ctx.bot_data["search_cache"][user_id] = {"subject": corrected, "courses": courses}
        await _send_search_page(update, ctx, user_id, page=0, edit=False)
    else:
        # Multiple candidates → show buttons
        lines = [
            f"No exact match for *{_escape_md(subject)}*\\.",
            "Which department did you mean?",
        ]
        buttons = []
        for m in matches:
            label = f"{m['value']} — {m['label']}"
            buttons.append([InlineKeyboardButton(label, callback_data=f"search_subj:{m['value']}")])
        await update.message.reply_text(
            "\n".join(lines),
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=InlineKeyboardMarkup(buttons),
        )


async def _send_search_page(
    update: Update,
    ctx: ContextTypes.DEFAULT_TYPE,
    user_id: str,
    page: int,
    edit: bool,
):
    """Send (or edit) one paginated page of search results."""
    cache   = ctx.bot_data["search_cache"].get(user_id)
    if not cache:
        text = "Search results expired\\. Run /search again\\."
        if edit:
            await update.callback_query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN_V2)
        else:
            await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2)
        return

    subject = cache["subject"]
    courses = cache["courses"]
    total   = len(courses)
    start   = page * SEARCH_PAGE_SIZE
    end     = min(start + SEARCH_PAGE_SIZE, total)
    page_courses = courses[start:end]

    lines = [f"*{_escape_md(subject)} courses \\({ctx.bot_data['term']}\\)* — {total} total\n"]
    for c in page_courses:
        num   = _escape_md(c["number"])
        title = _escape_md(c["title"])
        lines.append(f"• `{num}` \\- {title}")

    lines.append(f"\n_Showing {start + 1}–{end} of {total}_")

    nav_buttons: list[InlineKeyboardButton] = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(
            "← Previous",
            callback_data=f"search_more:{user_id}:{page - 1}",
        ))
    if end < total:
        remaining = total - end
        nav_buttons.append(InlineKeyboardButton(
            f"Show More ({remaining} left)",
            callback_data=f"search_more:{user_id}:{page + 1}",
        ))

    markup = InlineKeyboardMarkup([nav_buttons]) if nav_buttons else None

    text = "\n".join(lines)
    if edit:
        await update.callback_query.edit_message_text(
            text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=markup
        )
    else:
        await update.message.reply_text(
            text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=markup
        )


async def cb_search_more(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Handle the 'Show More' button on a search results page."""
    query = update.callback_query
    await query.answer()

    _, user_id, page_str = query.data.split(":", 2)
    page = int(page_str)
    await _send_search_page(update, ctx, user_id, page=page, edit=True)


# ── /sections ─────────────────────────────────────────────────────────────────

async def cmd_sections(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if len(ctx.args) < 2:
        await update.message.reply_text("Usage: /sections COM SCI 131")
        return

    subject, number = _parse_course_args(ctx.args)
    term = ctx.bot_data["term"]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]

    await update.message.reply_text(f"Fetching sections for {subject} {number}…")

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
        icon = {"Open": "🟢", "Closed": "🔴", "Waitlist": "🟡"}.get(s["status"], "⚪")
        line = (
            f"{icon} {_escape_md(s['type'])} {_escape_md(s['number'])} "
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


# ── /track ────────────────────────────────────────────────────────────────────

async def cmd_track(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if len(ctx.args) < 2:
        await update.message.reply_text("Usage: /track COM SCI 131")
        return

    subject, number = _parse_course_args(ctx.args)
    term = ctx.bot_data["term"]
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]

    await update.message.reply_text(f"Fetching {subject} {number} to set up tracking…")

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


# ── /list ─────────────────────────────────────────────────────────────────────

async def cmd_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]
    tracked = trk.list_tracked()

    if not tracked:
        await update.message.reply_text("Not tracking anything. Use /track or /sections to start.")
        return

    lines = ["*Currently tracking:*\n"]
    for s in tracked:
        icon = {"Open": "🟢", "Closed": "🔴", "Waitlist": "🟡"}.get(s.last_status, "⚪")
        line = (
            f"{icon} {_escape_md(s.course_label)} "
            f"{_escape_md(s.type)} {_escape_md(s.number)} "
            f"\\| {_escape_md(s.last_status)} "
            f"\\| {_escape_md(s.days)} {_escape_md(s.time)}"
            f"\n   ID: `{s.section_id}`"
        )
        lines.append(line)

    lines.append(f"\nUse /untrack `ID` to remove one, or /stop to clear all\\.")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN_V2)


# ── /untrack ──────────────────────────────────────────────────────────────────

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


# ── /stop ─────────────────────────────────────────────────────────────────────

async def cmd_stop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    trk: tracker_mod.Tracker = ctx.bot_data["tracker"]
    count = len(trk.sections)
    trk.clear()
    await update.message.reply_text(f"Cleared {count} tracked sections. All tracking stopped.")


# ── /subjects ─────────────────────────────────────────────────────────────────

async def cmd_subjects(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /subjects         – explain usage and show total count
    /subjects QUERY   – fuzzy-search subject areas and show official codes
    """
    subjects = await _get_subjects(ctx)
    if not subjects:
        await update.message.reply_text(
            "Could not load subject areas from UCLA. Try again in a moment."
        )
        return

    if not ctx.args:
        await update.message.reply_text(
            f"UCLA has *{len(subjects)} subject areas* this term\\.\n\n"
            "Use `/subjects QUERY` to find the official code for any department\\.\n\n"
            "*Examples:*\n"
            "• `/subjects computer science`\n"
            "• `/subjects physics`\n"
            "• `/subjects bio`\n"
            "• `/subjects math`\n\n"
            "You can then use the code with `/search`, `/sections`, or `/track`\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    query   = " ".join(ctx.args)
    matches = _fuzzy_match_subject(query, subjects)

    if not matches:
        await update.message.reply_text(
            f"No subject areas found matching *{_escape_md(query)}*\\.\n"
            "Try a broader term or check your spelling\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    lines = [f"*Subject areas matching \"{_escape_md(query)}\":*\n"]
    buttons = []
    for m in matches:
        code  = _escape_md(m["value"])
        label = _escape_md(m["label"])
        lines.append(f"• `{code}` — {label}")
        buttons.append([InlineKeyboardButton(
            f"Search {m['value']}",
            callback_data=f"search_subj:{m['value']}",
        )])

    lines.append(
        "\n_Tap a button below to search that subject, "
        "or use `/search CODE` directly\\._"
    )

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def cb_search_subject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Inline button: run a search for a confirmed subject code."""
    query  = update.callback_query
    await query.answer()

    subject = query.data.split(":", 1)[1]
    term    = ctx.bot_data["term"]
    user_id = str(query.from_user.id)

    await query.edit_message_text(f"Searching {subject} courses…")

    try:
        courses = await asyncio.to_thread(scraper.get_courses, term, subject)
    except Exception as e:
        await query.edit_message_text(f"Error fetching courses: {e}")
        return

    if not courses:
        await query.edit_message_text(
            f"No courses found for {subject} in term {term}.\n"
            "The department may not be offering classes this term."
        )
        return

    ctx.bot_data["search_cache"][user_id] = {"subject": subject, "courses": courses}
    await _send_search_page(update, ctx, user_id, page=0, edit=True)


# ── /casb ─────────────────────────────────────────────────────────────────────

async def cmd_casb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /casb                – show category selection menu
    /casb core           – Methodology Core
    /casb bioinformatics – Bioinformatics Track
    /casb datascience    – Biological Data Sciences Track
    /casb dynamical      – Dynamical Modeling Track
    /casb lifesci        – Life Science Electives
    """
    if ctx.args:
        cat_key = ctx.args[0].lower().strip()
        if cat_key in casb_mod.CASB_CATEGORIES:
            text, markup = _build_casb_category_message(cat_key)
            await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=markup)
            return
        else:
            known = ", ".join(casb_mod.CASB_CATEGORIES.keys())
            await update.message.reply_text(
                f"Unknown category '{cat_key}'.\nValid categories: {known}"
            )
            return

    # No args → show category menu
    text, markup = _build_casb_menu()
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=markup)


def _build_casb_menu() -> tuple[str, InlineKeyboardMarkup]:
    """Build the top-level /casb category selection message."""
    lines = [
        "*CaSB Upper\\-Division Course Catalog*",
        "_Effective Spring 2024 and forward_\n",
        "Select a category to browse courses:",
    ]
    buttons = []
    for key, cat in casb_mod.CASB_CATEGORIES.items():
        buttons.append([InlineKeyboardButton(cat["label"], callback_data=f"casb_cat:{key}")])
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


def _build_casb_category_message(cat_key: str) -> tuple[str, InlineKeyboardMarkup]:
    """Build the course list message for one CaSB category."""
    cat     = casb_mod.CASB_CATEGORIES[cat_key]
    courses = cat["courses"]

    header_lines = [
        f"*{_escape_md(cat['label'])}*",
        f"_{_escape_md(cat['description'])}_\n",
    ]

    chem14c_warning = (
        "⚠️ *All courses in this section require CHEM 14C*\n"
        if cat_key == "bioinformatics"
        else ""
    )
    if chem14c_warning:
        header_lines.append(chem14c_warning)

    course_lines: list[str] = []
    for c in courses:
        subj   = _escape_md(c["subject"])
        num    = _escape_md(c["number"])
        title  = _escape_md(c["title"])
        flag   = " ⚠️ _CHEM 14C req_" if c.get("chem_14c") and cat_key != "bioinformatics" else ""
        note   = f"\n    _↳ {_escape_md(c['note'])}_" if c.get("note") else ""
        course_lines.append(f"• `{subj} {num}` – {title}{flag}{note}")

    # Life sci track: also list biochemistry separately since it's noteworthy
    if cat_key == "lifesci":
        area_header = "\n_Areas: Biochemistry \\(⚠️ CHEM 14C\\), Ecology, Epidemiology, Genetics, Neurosystems, Physiology_"
        course_lines.insert(0, area_header)

    back_button = InlineKeyboardButton("← Back to Categories", callback_data="casb_back")
    markup = InlineKeyboardMarkup([[back_button]])

    all_lines = header_lines + course_lines
    text = "\n".join(all_lines)

    # Telegram message limit is 4096 chars; truncate if necessary
    if len(text) > 4000:
        text = text[:3960] + "\n_\\.\\.\\. \\(truncated — use /casb to see full list\\)_"

    return text, markup


async def cb_casb_category(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Inline button: show courses for a CaSB category."""
    query = update.callback_query
    await query.answer()

    cat_key = query.data.split(":", 1)[1]
    if cat_key not in casb_mod.CASB_CATEGORIES:
        await query.edit_message_text("Unknown category.")
        return

    text, markup = _build_casb_category_message(cat_key)
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=markup)


async def cb_casb_back(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Inline button: go back to the CaSB category menu."""
    query = update.callback_query
    await query.answer()
    text, markup = _build_casb_menu()
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=markup)


# ── /bruinwalk ────────────────────────────────────────────────────────────────

async def cmd_bruinwalk(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /bruinwalk COM SCI 131
    Fetches professor ratings and grade distribution from BruinWalk.
    """
    if len(ctx.args) < 2:
        await update.message.reply_text(
            "Usage: /bruinwalk SUBJECT NUMBER\n"
            "Example: /bruinwalk COM SCI 131"
        )
        return

    subject, number = _parse_course_args(ctx.args)
    await update.message.reply_text(
        f"Looking up {subject} {number} on BruinWalk… (this may take a moment)"
    )

    data = await asyncio.to_thread(bw_mod.get_course_data, subject, number)

    if data is None:
        await update.message.reply_text(
            f"Could not find {subject} {number} on BruinWalk.\n\n"
            f"This usually means the course hasn't been reviewed yet "
            f"or BruinWalk uses a slightly different name for this subject.\n\n"
            f"You can search manually at: https://www.bruinwalk.com"
        )
        return

    url   = data["url"]
    profs = data.get("professors", [])

    lines: list[str] = [
        f"*BruinWalk: {_escape_md(subject)} {_escape_md(number)}*",
        f"[View on BruinWalk]({url})\n",
    ]

    if not profs:
        lines.append("_No professor reviews found for this course yet\\._")
    else:
        lines.append(f"*{len(profs)} professor(s) reviewed:*\n")
        for p in profs:
            name    = _escape_md(p["name"])
            overall = p.get("overall_rating")
            n_rat   = p.get("num_ratings")
            rating_str = _escape_md(bw_mod.stars(overall))
            n_str = f" \\({n_rat} reviews\\)" if n_rat else ""

            lines.append(f"*{name}*{n_str}")
            lines.append(f"Overall: {rating_str}")

            # Sub-ratings
            subs = []
            for key, label in [("easiness", "Ease"), ("clarity", "Clarity"),
                                ("workload", "Workload"), ("helpfulness", "Help")]:
                v = p.get(key)
                if v is not None:
                    subs.append(f"{label}: {v:.1f}")
            if subs:
                lines.append("  ".join(_escape_md(s) for s in subs))

            # Grade distribution (most recent quarter)
            gd = p.get("grade_distribution")
            if gd and gd.get("grades"):
                quarter = _escape_md(gd.get("quarter", ""))
                bar = bw_mod.format_grade_bar(gd["grades"])
                if quarter:
                    lines.append(f"_Grade dist \\({quarter}\\):_")
                else:
                    lines.append("_Grade distribution:_")
                lines.append(f"```\n{bar}\n```")
            else:
                lines.append("_Grade distribution: not available_")

            lines.append("")  # blank line between professors

    lines.append("_Source: BruinWalk \\(community reviews\\)_")

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN_V2,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


# ──────────────────────────────────────────────────────────────────────────────
# Callback Queries (Inline Buttons) — original tracking handlers
# ──────────────────────────────────────────────────────────────────────────────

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


# ──────────────────────────────────────────────────────────────────────────────
# Background Polling
# ──────────────────────────────────────────────────────────────────────────────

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


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _parse_course_args(args: list[str]) -> tuple[str, str]:
    """
    Parse command args into (subject_code, course_number).
    'COM SCI 131' → ('COM SCI', '131')
    The last token is always the course number.
    """
    number  = args[-1].upper()
    subject = " ".join(args[:-1]).upper()
    return subject, number


async def _fetch_course_sections(term: str, subject: str, number: str):
    """
    Find a specific course by subject + number and fetch its sections.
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


async def _get_subjects(ctx: ContextTypes.DEFAULT_TYPE) -> list[dict]:
    """
    Return the cached list of UCLA subject areas, fetching it on first call.
    Each entry: {"label": "Computer Science", "value": "COM SCI"}
    """
    if ctx.bot_data["subjects_list"] is None:
        try:
            subjects = await asyncio.to_thread(scraper.get_subject_areas)
            ctx.bot_data["subjects_list"] = subjects
        except Exception as e:
            log.error("Could not load subject areas: %s", e)
            return []
    return ctx.bot_data["subjects_list"] or []


def _fuzzy_match_subject(query: str, subjects: list[dict]) -> list[dict]:
    """
    Find subject areas that best match a free-text query.

    Scoring tiers (first exact match short-circuits everything):
      80 – query contained in code, or code contained in query
      70 – query contained in label
      60 – code starts with query
      55 – label starts with query
      up to 50 – fraction of query words found in label/code
      up to 30 – partial-word prefix bonus (query word is prefix of a label word)
      up to 40 – difflib ratio against label
      up to 30 – difflib ratio against code

    Returns up to 5 results sorted by score, or [] if nothing scores above 12.
    """
    q       = query.lower().strip()
    q_words = set(_re.split(r"\s+", q))

    # Short-circuit: exact code or label match
    for s in subjects:
        if s["value"].lower() == q or s["label"].lower() == q:
            return [s]

    scored: list[tuple[float, dict]] = []
    for s in subjects:
        code  = s["value"].lower()
        label = s["label"].lower()
        score = 0.0

        if q in code or code in q:
            score += 80
        if q in label:
            score += 70
        if code.startswith(q):
            score += 60
        if label.startswith(q):
            score += 55

        # Word-level overlap
        label_words = set(_re.split(r"\s+", label))
        code_words  = set(_re.split(r"\s+", code))
        all_words   = label_words | code_words
        matched     = q_words & all_words
        if matched:
            score += len(matched) / max(len(q_words), 1) * 50

        # Partial-word prefix (query word is a prefix of any label word, min 3 chars)
        for qw in q_words:
            if len(qw) >= 3 and any(lw.startswith(qw) for lw in all_words):
                score += 30
                break

        # difflib similarity
        score += difflib.SequenceMatcher(None, q, label).ratio() * 40
        score += difflib.SequenceMatcher(None, q, code).ratio()  * 30

        if score > 12:
            scored.append((score, s))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored[:5]]


_MD_ESCAPE_CHARS = r"_*[]()~`>#+-=|{}.!\\"

def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    result = []
    for ch in str(text):
        if ch in _MD_ESCAPE_CHARS:
            result.append("\\")
        result.append(ch)
    return "".join(result)
