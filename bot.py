"""
Trip Scrapper — Telegram Bot for MapLeads Pro v2.0
Full-featured Google Maps lead scraper via Telegram.

Features:
- Search Google Maps with filters
- Email & social link finder
- Export CSV/JSON/Excel
- Search history & saved searches
- Scheduled runs
- Usage stats dashboard
- Inline previews
"""

from __future__ import annotations

import os
import io
import json
import logging
import asyncio
import time
from datetime import datetime
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    InputFile, BotCommand
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ConversationHandler, ContextTypes, filters
)

import engine
import exports
import database as db
import locations as loc

# --- Config ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "8205089599:AAFPojVMI6elCkz19Z3ng0Pf9HIXUngWQq0")
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# Conversation states
SEARCH_QUERY, SEARCH_LIMIT, SEARCH_FILTERS, SEARCH_CONFIRM = range(4)
PICK_INDUSTRY, PICK_COUNTRY, PICK_STATE, PICK_CITY, CONFIRM_LOCATION = range(4, 9)
SAVE_NAME = 10
SCHEDULE_INTERVAL = 20
CUSTOM_QUERY = 30


# ============================================================
# HELPERS
# ============================================================

def uid(update: Update) -> str:
    return str(update.effective_user.id)


def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔍 New Search", callback_data="new_search"),
         InlineKeyboardButton("📧 Enrich Last", callback_data="enrich_last")],
        [InlineKeyboardButton("📂 Search History", callback_data="history"),
         InlineKeyboardButton("💾 Saved Searches", callback_data="saved")],
        [InlineKeyboardButton("⏰ Scheduled Runs", callback_data="schedules"),
         InlineKeyboardButton("📊 Usage Stats", callback_data="stats")],
        [InlineKeyboardButton("❓ Help", callback_data="help")],
    ])


def search_settings_keyboard(settings: dict):
    require = settings.get("require_data", "any")
    require_labels = {
        "any": "📋 All Results",
        "email": "📧 Must Have Email",
        "phone": "📞 Must Have Phone",
        "email_or_phone": "📧📞 Email OR Phone",
        "email_and_phone": "📧+📞 Email AND Phone",
        "socials": "🔗 Must Have Socials",
        "grade_a": "🏆 Grade A+ / A Only",
    }

    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"⭐ Min Rating: {settings.get('min_rating', 0)}", callback_data="filter_rating"),
         InlineKeyboardButton(f"📝 Min Reviews: {settings.get('min_reviews', 0)}", callback_data="filter_reviews")],
        [InlineKeyboardButton(f"📧 Emails: {'✅' if settings.get('find_emails', True) else '❌'}",
                              callback_data="toggle_emails"),
         InlineKeyboardButton(f"🌐 Socials: {'✅' if settings.get('find_socials', True) else '❌'}",
                              callback_data="toggle_socials")],
        [InlineKeyboardButton(f"🎯 {require_labels.get(require, 'All')}", callback_data="cycle_require")],
        [InlineKeyboardButton("📍 Set Location Radius", callback_data="filter_location")],
        [InlineKeyboardButton("✅ Start Search", callback_data="run_search"),
         InlineKeyboardButton("❌ Cancel", callback_data="cancel")],
    ])


def export_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📗 Excel", callback_data="export_xlsx"),
         InlineKeyboardButton("📄 CSV", callback_data="export_csv"),
         InlineKeyboardButton("📦 JSON", callback_data="export_json")],
        [InlineKeyboardButton("📊 Google Sheets", callback_data="export_gsheets")],
        [InlineKeyboardButton("💾 Save Search", callback_data="save_search"),
         InlineKeyboardButton("⏰ Schedule", callback_data="schedule_search")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")],
    ])


def format_lead_preview(leads: list[dict], max_items: int = 5) -> str:
    """Format leads for Telegram message preview."""
    grade_emoji = {"A+": "🏆", "A": "🥇", "B": "🥈", "C": "🥉", "D": "⬜"}

    lines = []
    for i, lead in enumerate(leads[:max_items], 1):
        grade = lead.get("lead_grade", "")
        g_emoji = grade_emoji.get(grade, "")
        rating = f"⭐ {lead['rating']}" if lead.get("rating") else ""
        phone = f"📞 {lead['phone']}" if lead.get("phone") else ""
        email = f"📧 {lead['emails'].split(',')[0].strip()}" if lead.get("emails") else ""
        socials = []
        if lead.get("facebook"): socials.append("FB")
        if lead.get("instagram"): socials.append("IG")
        if lead.get("twitter"): socials.append("X")
        if lead.get("linkedin"): socials.append("LI")
        social_str = f"🔗 {', '.join(socials)}" if socials else ""

        parts = [f"*{i}. {lead['name']}* {g_emoji} {grade}"]
        if lead.get("address"):
            parts.append(f"   📍 {lead['address'][:50]}")
        info_parts = [x for x in [rating, phone, email, social_str] if x]
        if info_parts:
            parts.append(f"   {' | '.join(info_parts)}")
        lines.append("\n".join(parts))

    return "\n\n".join(lines)


def format_stats_message(stats: dict) -> str:
    return (
        "📊 *Usage Dashboard*\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📅 Period: Last {stats['period_days']} days\n\n"
        f"🔍 Searches: *{stats['total_searches']}*\n"
        f"📍 Leads scraped: *{stats['total_leads']}*\n"
        f"📧 Emails found: *{stats['total_emails']}*\n"
        f"💾 Exports: *{stats['total_exports']}*\n"
    )


def format_data_quality(stats: dict) -> str:
    def bar(pct):
        filled = int(pct / 100 * 10)
        return "█" * filled + "░" * (10 - filled)

    return (
        "📈 *Data Quality Report*\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📍 Total: *{stats['total']}* leads\n\n"
        f"📞 Phone:   {bar(stats['pct_phone'])} {stats['pct_phone']}%\n"
        f"🌐 Website: {bar(stats['pct_website'])} {stats['pct_website']}%\n"
        f"📧 Email:   {bar(stats['pct_email'])} {stats['pct_email']}%\n"
        f"⭐ Rating:  {bar(stats['pct_rating'])} {stats['pct_rating']}%\n"
        f"🔗 Socials: {bar(stats['pct_socials'])} {stats['pct_socials']}%\n"
        f"\n⭐ Avg Rating: *{stats['avg_rating']}*"
    )


# ============================================================
# COMMAND HANDLERS
# ============================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.log_usage(uid(update), "start")

    text = (
        f"👋 Hey {user.first_name}!\n\n"
        "🗺️ *Trip Scrapper* — Google Maps Lead Scraper\n\n"
        "I extract business leads from Google Maps:\n"
        "• Names, addresses, phone numbers\n"
        "• Emails scraped from websites\n"
        "• Social media links (FB, IG, X, LinkedIn)\n"
        "• Ratings, reviews, business type\n\n"
        "Export to Excel, CSV, or JSON.\n"
        "What would you like to do?"
    )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔍 How to Search", callback_data="help_search"),
         InlineKeyboardButton("📧 Email Finder", callback_data="help_emails")],
        [InlineKeyboardButton("💾 Exports", callback_data="help_exports"),
         InlineKeyboardButton("⏰ Scheduling", callback_data="help_schedule")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")],
    ])

    text = (
        "❓ *Trip Scrapper — Help Center*\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "Trip Scrapper finds business leads from Google Maps "
        "and extracts their contact info.\n\n"
        "📌 *Quick Start:*\n"
        "1️⃣ Tap 🔍 *New Search*\n"
        "2️⃣ Pick an industry and location\n"
        "3️⃣ Choose how many leads\n"
        "4️⃣ Export to Excel, CSV, or JSON\n\n"
        "*Commands:*\n"
        "/start — Main menu\n"
        "/search `<query>` — Quick search\n"
        "/history — Search history\n"
        "/saved — Saved searches\n"
        "/schedules — Scheduled runs\n"
        "/stats — Usage dashboard\n\n"
        "Tap a topic below for details:"
    )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


# ============================================================
# SEARCH FLOW
# ============================================================

async def search_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Quick search: /search <query> [limit]"""
    if not SERPAPI_KEY:
        await update.message.reply_text("❌ SERPAPI\\_KEY not configured. Contact the bot admin.")
        return

    args = context.args
    if not args:
        # Start interactive search
        context.user_data["search_settings"] = {
            "query": "", "limit": 20, "min_rating": 0, "min_reviews": 0,
            "find_emails": True, "find_socials": True,
            "lat": None, "lng": None, "radius": None,
        }
        await update.message.reply_text("🔍 *What do you want to search?*\n\nExample: `restaurants in Lagos`",
                                        parse_mode="Markdown")
        return SEARCH_QUERY

    # Parse quick search
    query_parts = []
    limit = 20
    for arg in args:
        if arg.isdigit():
            limit = int(arg)
        else:
            query_parts.append(arg)

    query = " ".join(query_parts)
    if not query:
        await update.message.reply_text("❌ Provide a search query. Example: `/search restaurants in Lagos`",
                                        parse_mode="Markdown")
        return

    await _run_search(update, context, query, limit)


async def search_query_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text.strip()
    if not query:
        await update.message.reply_text("❌ Please enter a search query.")
        return SEARCH_QUERY

    context.user_data["search_settings"]["query"] = query
    await update.message.reply_text(
        f"🔍 *Query:* `{query}`\n\n📊 How many leads? (default: 20)",
        parse_mode="Markdown"
    )
    return SEARCH_LIMIT


async def search_limit_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    try:
        limit = max(int(text), 1)
    except ValueError:
        limit = 20

    settings = context.user_data["search_settings"]
    settings["limit"] = limit

    await update.message.reply_text(
        f"🔍 *Query:* `{settings['query']}`\n"
        f"📊 *Limit:* {limit}\n\n"
        "Configure filters or start searching:",
        parse_mode="Markdown",
        reply_markup=search_settings_keyboard(settings)
    )
    return SEARCH_CONFIRM


async def filter_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    settings = context.user_data.get("search_settings", {})

    if query.data == "toggle_emails":
        settings["find_emails"] = not settings.get("find_emails", True)
    elif query.data == "toggle_socials":
        settings["find_socials"] = not settings.get("find_socials", True)
    elif query.data == "filter_rating":
        current = settings.get("min_rating", 0)
        settings["min_rating"] = (current + 1) % 6
    elif query.data == "filter_reviews":
        current = settings.get("min_reviews", 0)
        cycle = [0, 5, 10, 25, 50, 100]
        idx = (cycle.index(current) + 1) % len(cycle) if current in cycle else 0
        settings["min_reviews"] = cycle[idx]
    elif query.data == "cycle_require":
        require_cycle = ["any", "email", "phone", "email_or_phone", "email_and_phone", "socials", "grade_a"]
        current = settings.get("require_data", "any")
        idx = (require_cycle.index(current) + 1) % len(require_cycle) if current in require_cycle else 0
        settings["require_data"] = require_cycle[idx]
    elif query.data == "run_search":
        await query.edit_message_text("⏳ Starting search...")
        await _run_search(update, context, settings["query"], settings["limit"], settings=settings)
        return ConversationHandler.END
    elif query.data == "cancel":
        await query.edit_message_text("❌ Search cancelled.", reply_markup=main_menu_keyboard())
        return ConversationHandler.END

    await query.edit_message_text(
        f"🔍 *Query:* `{settings['query']}`\n"
        f"📊 *Limit:* {settings['limit']}\n\n"
        "Configure filters or start searching:",
        parse_mode="Markdown",
        reply_markup=search_settings_keyboard(settings)
    )
    return SEARCH_CONFIRM


async def _run_search(update: Update, context: ContextTypes.DEFAULT_TYPE,
                      query: str, limit: int, settings: dict = None):
    """Execute the actual search and send results."""
    settings = settings or {}
    user_id = uid(update)
    chat = update.effective_chat

    # Send initial status
    status_msg = await context.bot.send_message(
        chat.id,
        f"🔍 Searching Google Maps...\n\n"
        f"*Query:* `{query}`\n*Limit:* {limit}",
        parse_mode="Markdown"
    )

    # Scrape
    last_update_time = [time.time()]

    async def progress_update(scraped, total, msg):
        now = time.time()
        if now - last_update_time[0] > 3:
            last_update_time[0] = now
            pct = int(scraped / max(total, 1) * 100)
            bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
            try:
                await status_msg.edit_text(
                    f"🔍 Scraping Google Maps...\n\n"
                    f"{bar} {pct}% ({scraped}/{total})\n"
                    f"📍 {msg}",
                    parse_mode="Markdown"
                )
            except Exception:
                pass

    # Run scraping in thread pool
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(None, lambda: engine.scrape_google_maps(
        query=query,
        api_key=SERPAPI_KEY,
        limit=limit,
        min_rating=settings.get("min_rating", 0),
        max_rating=settings.get("max_rating", 5),
        min_reviews=settings.get("min_reviews", 0),
        lat=settings.get("lat"),
        lng=settings.get("lng"),
        radius=settings.get("radius"),
    ))

    if not results:
        await status_msg.edit_text("❌ No results found. Try a different query.")
        return

    # Enrich with emails + socials
    if settings.get("find_emails", True) or settings.get("find_socials", True):
        await status_msg.edit_text(
            f"📧 Finding emails & social links for {len(results)} businesses...\n\n"
            f"░░░░░░░░░░ 0%"
        )
        results = await loop.run_in_executor(None, lambda: engine.enrich_leads(results))

    # Deduplicate
    results = engine.deduplicate(results)

    # Score leads
    results = engine.score_all_leads(results)

    # Apply data requirement filter
    require = settings.get("require_data", "any")
    if require != "any":
        pre_filter = len(results)
        results = engine.filter_leads_by_requirement(results, require)
        if len(results) < pre_filter:
            await context.bot.send_message(
                chat.id,
                f"🎯 Filter applied: {pre_filter} → {len(results)} leads (require: {require})"
            )

    if not results:
        await status_msg.edit_text("❌ No leads matched your filter criteria. Try relaxing filters.")
        return

    # Store in context
    context.user_data["last_results"] = results
    context.user_data["last_query"] = query

    # Save to history
    emails_found = sum(1 for r in results if r.get("emails"))
    db.add_search_history(user_id, query, limit, len(results), emails_found, settings)
    db.log_usage(user_id, "search", f"{query} ({len(results)} results)")

    # Stats
    stats = engine.compute_stats(results)

    # Grade breakdown
    grades = {}
    for r in results:
        g = r.get("lead_grade", "D")
        grades[g] = grades.get(g, 0) + 1

    grade_line = " | ".join([f"{g}: *{c}*" for g, c in sorted(grades.items())])

    # Send preview
    preview = format_lead_preview(results, max_items=5)
    quality = format_data_quality(stats)

    # Usage info
    remaining = db.check_search_limit(user_id)

    await status_msg.edit_text(
        f"✅ *Found {len(results)} leads!*\n\n"
        f"🏆 *Lead Grades:* {grade_line}\n\n"
        f"{preview}\n\n"
        f"{'─' * 30}\n\n"
        f"{quality}",
        parse_mode="Markdown",
        reply_markup=export_keyboard()
    )


# ============================================================
# EXPORT HANDLERS
# ============================================================

async def export_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    results = context.user_data.get("last_results", [])
    if not results:
        await query.edit_message_text("❌ No results to export. Run a search first.",
                                      reply_markup=main_menu_keyboard())
        return

    user_id = uid(update)
    search_query = context.user_data.get("last_query", "leads")

    fmt_map = {
        "export_xlsx": ("xlsx", exports.export_excel),
        "export_csv": ("csv", exports.export_csv),
        "export_json": ("json", exports.export_json),
    }

    if query.data in fmt_map:
        fmt, export_fn = fmt_map[query.data]
        filename = exports.auto_filename(search_query, fmt)
        filepath = str(DATA_DIR / filename)

        await query.edit_message_text(f"💾 Exporting {len(results)} leads to {fmt.upper()}...")

        try:
            export_fn(results, filepath)
            db.log_usage(user_id, "export", f"{fmt} ({len(results)} leads)")

            with open(filepath, "rb") as f:
                await context.bot.send_document(
                    update.effective_chat.id,
                    document=InputFile(f, filename=filename),
                    caption=f"📁 *{len(results)} leads* — `{search_query}`",
                    parse_mode="Markdown"
                )

            # Clean up file
            Path(filepath).unlink(missing_ok=True)

        except Exception as e:
            logger.error(f"Export error: {e}")
            await context.bot.send_message(update.effective_chat.id, f"❌ Export failed: {e}")

        # Show menu again
        await context.bot.send_message(
            update.effective_chat.id, "What's next?", reply_markup=export_keyboard()
        )


# ============================================================
# HISTORY & SAVED SEARCHES
# ============================================================

async def history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()

    user_id = uid(update)
    history = db.get_search_history(user_id, limit=10)

    if not history:
        text = "📂 *Search History*\n\nNo searches yet. Try /search!"
        if query:
            await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
        else:
            await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
        return

    lines = ["📂 *Search History*\n"]
    for i, h in enumerate(history, 1):
        ts = datetime.fromtimestamp(h["created_at"]).strftime("%b %d, %H:%M")
        lines.append(
            f"{i}. `{h['query']}`\n"
            f"   📍 {h['results_count']} leads | 📧 {h['emails_found']} emails | 🕐 {ts}"
        )

    text = "\n".join(lines)

    if query:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
    else:
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())


async def history_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await history_callback(update, context)


# ============================================================
# SAVED SEARCHES
# ============================================================

async def save_search_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    results = context.user_data.get("last_results")
    if not results:
        await query.edit_message_text("❌ No search to save.", reply_markup=main_menu_keyboard())
        return

    await query.edit_message_text("💾 *Save Search*\n\nSend me a name for this search:",
                                  parse_mode="Markdown")
    return SAVE_NAME


async def save_name_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()[:50]
    user_id = uid(update)
    search_query = context.user_data.get("last_query", "")
    settings = context.user_data.get("search_settings", {})

    search_id = db.save_search(user_id, name, search_query, settings.get("limit", 20), settings)
    db.log_usage(user_id, "save_search", name)

    await update.message.reply_text(
        f"✅ Saved as *{name}*! (ID: {search_id})\n\nUse /saved to view your saved searches.",
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END


async def saved_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()

    user_id = uid(update)
    saved = db.get_saved_searches(user_id)

    if not saved:
        text = "💾 *Saved Searches*\n\nNo saved searches yet."
        if query:
            await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
        else:
            await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
        return

    lines = ["💾 *Saved Searches*\n"]
    buttons = []
    for s in saved:
        ts = datetime.fromtimestamp(s["created_at"]).strftime("%b %d")
        lines.append(f"• *{s['name']}* — `{s['query']}` ({s['limit_count']} limit) — {ts}")
        buttons.append([
            InlineKeyboardButton(f"▶️ Run: {s['name']}", callback_data=f"run_saved_{s['id']}"),
            InlineKeyboardButton("🗑", callback_data=f"del_saved_{s['id']}"),
        ])

    buttons.append([InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")])

    text = "\n".join(lines)
    if query:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(buttons))
    else:
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(buttons))


async def saved_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await saved_callback(update, context)


async def run_saved_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    search_id = int(data.replace("run_saved_", ""))
    user_id = uid(update)

    saved = db.get_saved_searches(user_id)
    search = next((s for s in saved if s["id"] == search_id), None)

    if not search:
        await query.edit_message_text("❌ Saved search not found.")
        return

    filters = json.loads(search.get("filters", "{}"))
    await query.edit_message_text(f"🔍 Running saved search: *{search['name']}*...", parse_mode="Markdown")
    await _run_search(update, context, search["query"], search["limit_count"], settings=filters)


async def del_saved_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    search_id = int(query.data.replace("del_saved_", ""))
    user_id = uid(update)

    if db.delete_saved_search(search_id, user_id):
        await query.answer("✅ Deleted!")
    else:
        await query.answer("❌ Not found.")

    await saved_callback(update, context)


# ============================================================
# SCHEDULED RUNS
# ============================================================

async def schedule_search_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not context.user_data.get("last_query"):
        await query.edit_message_text("❌ No search to schedule. Run a search first.",
                                      reply_markup=main_menu_keyboard())
        return

    await query.edit_message_text(
        "⏰ *Schedule This Search*\n\n"
        "How often should it run? Send interval in hours.\n\n"
        "Examples: `24` (daily), `168` (weekly), `12` (twice daily)",
        parse_mode="Markdown"
    )
    return SCHEDULE_INTERVAL


async def schedule_interval_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        hours = max(1, int(update.message.text.strip()))
    except ValueError:
        hours = 24

    user_id = uid(update)
    query = context.user_data.get("last_query", "")
    settings = context.user_data.get("search_settings", {})

    run_id = db.schedule_run(user_id, query, settings.get("limit", 20), hours, settings)
    db.log_usage(user_id, "schedule", f"every {hours}h: {query}")

    await update.message.reply_text(
        f"✅ *Scheduled!*\n\n"
        f"🔍 `{query}`\n"
        f"⏰ Every {hours} hours\n"
        f"🆔 Schedule ID: {run_id}\n\n"
        f"Use /schedules to manage.",
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END


async def schedules_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()

    user_id = uid(update)
    schedules = db.get_user_schedules(user_id)

    if not schedules:
        text = "⏰ *Scheduled Runs*\n\nNo active schedules."
        if query:
            await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
        else:
            await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
        return

    lines = ["⏰ *Scheduled Runs*\n"]
    buttons = []
    for s in schedules:
        next_run = datetime.fromtimestamp(s["next_run"]).strftime("%b %d, %H:%M")
        lines.append(f"• `{s['query']}` — every {s['interval_hours']}h — next: {next_run}")
        buttons.append([
            InlineKeyboardButton(f"❌ Cancel #{s['id']}", callback_data=f"cancel_sched_{s['id']}")
        ])

    buttons.append([InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")])

    text = "\n".join(lines)
    if query:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(buttons))
    else:
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(buttons))


async def schedules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await schedules_callback(update, context)


async def cancel_sched_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    sched_id = int(query.data.replace("cancel_sched_", ""))
    user_id = uid(update)

    if db.cancel_schedule(sched_id, user_id):
        await query.answer("✅ Cancelled!")
    else:
        await query.answer("❌ Not found.")

    await schedules_callback(update, context)


# ============================================================
# USAGE STATS
# ============================================================

async def stats_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()

    user_id = uid(update)
    stats = db.get_usage_stats(user_id, days=30)
    text = format_stats_message(stats)

    if query:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())
    else:
        await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await stats_callback(update, context)


# ============================================================
# ENRICH LAST RESULTS
# ============================================================

async def enrich_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    results = context.user_data.get("last_results", [])
    if not results:
        await query.edit_message_text("❌ No results to enrich. Run a search first.",
                                      reply_markup=main_menu_keyboard())
        return

    await query.edit_message_text(f"📧 Enriching {len(results)} leads with emails & social links...")

    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(None, lambda: engine.enrich_leads(results))
    context.user_data["last_results"] = results

    stats = engine.compute_stats(results)
    quality = format_data_quality(stats)

    await context.bot.send_message(
        update.effective_chat.id,
        f"✅ *Enrichment complete!*\n\n{quality}",
        parse_mode="Markdown",
        reply_markup=export_keyboard()
    )


# ============================================================
# MENU NAVIGATION
# ============================================================

async def main_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "🗺️ *Trip Scrapper* — What would you like to do?",
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard()
    )


async def new_search_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    context.user_data["search_settings"] = {
        "query": "", "limit": 20, "min_rating": 0, "min_reviews": 0,
        "find_emails": True, "find_socials": True,
        "lat": None, "lng": None, "radius": None,
        "industry": "", "country": "", "state": "", "city": "",
    }

    # Show search type choice
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🏭 Pick Industry + Location", callback_data="guided_search")],
        [InlineKeyboardButton("✏️ Type Custom Query", callback_data="custom_search")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")],
    ])

    await query.edit_message_text(
        "🔍 *New Search*\n\n"
        "How would you like to search?\n\n"
        "🏭 *Guided* — Pick an industry and location from menus\n"
        "✏️ *Custom* — Type your own search query",
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    return PICK_INDUSTRY


async def guided_search_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    # Show industry picker — paginated, 2 columns
    industries = loc.get_industry_names()
    buttons = []
    row = []
    for emoji, name in industries:
        row.append(InlineKeyboardButton(f"{emoji} {name}", callback_data=f"ind_{name}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton("🏠 Cancel", callback_data="cancel")])
    buttons.append([InlineKeyboardButton("✏️ Industry not listed? Use Custom Search", callback_data="custom_search")])

    await query.edit_message_text(
        "🏭 *Pick an Industry*\n\n"
        "What type of business are you looking for?\n\n"
        "_Don't see your industry? Tap Custom Search below._",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    return PICK_INDUSTRY


async def custom_search_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        "✏️ *Custom Search*\n\n"
        "Type your search query.\n\n"
        "Examples:\n"
        "• `restaurants in Lagos, Nigeria`\n"
        "• `plumbers in London, UK`\n"
        "• `dentists near Victoria Island`",
        parse_mode="Markdown"
    )
    return CUSTOM_QUERY


async def custom_query_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text.strip()
    if not query:
        await update.message.reply_text("❌ Please enter a search query.")
        return CUSTOM_QUERY

    context.user_data["search_settings"]["query"] = query
    await update.message.reply_text(
        f"🔍 *Query:* `{query}`\n\n📊 How many leads? (default: 20)",
        parse_mode="Markdown"
    )
    return SEARCH_LIMIT


async def industry_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    industry = query.data.replace("ind_", "")
    context.user_data["search_settings"]["industry"] = industry

    # Show country picker
    countries = loc.get_countries()
    buttons = []
    row = []
    for country in countries:
        row.append(InlineKeyboardButton(country, callback_data=f"country_{country}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton("⬅️ Back to Industries", callback_data="guided_search")])
    buttons.append([InlineKeyboardButton("✏️ Country not listed? Use Custom Search", callback_data="custom_search")])

    await query.edit_message_text(
        f"✅ *Industry:* {industry}\n\n"
        "🌍 *Pick a Country*\n\n"
        "Where should I search?\n\n"
        "_Don't see your country? Tap Custom Search below._",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    return PICK_COUNTRY


async def country_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    country = query.data.replace("country_", "")
    context.user_data["search_settings"]["country"] = country
    industry = context.user_data["search_settings"]["industry"]

    # Show state picker
    states = loc.get_states(country)
    buttons = []

    # Add "All of Country" option at top
    buttons.append([InlineKeyboardButton(f"📍 All of {country}", callback_data=f"allcountry_{country}")])

    row = []
    for state in states:
        row.append(InlineKeyboardButton(f"📍 {state}", callback_data=f"state_{state}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton("⬅️ Back to Countries", callback_data="guided_search_countries")])
    buttons.append([InlineKeyboardButton("✏️ Region not listed? Use Custom Search", callback_data="custom_search")])

    await query.edit_message_text(
        f"✅ *Industry:* {industry}\n"
        f"✅ *Country:* {country}\n\n"
        "🏛️ *Pick a State / Region*\n\n"
        "_Don't see your region? Tap Custom Search below._",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    return PICK_STATE


async def back_to_countries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to country selection."""
    query = update.callback_query
    await query.answer()

    industry = context.user_data["search_settings"]["industry"]
    countries = loc.get_countries()
    buttons = []
    row = []
    for country in countries:
        row.append(InlineKeyboardButton(country, callback_data=f"country_{country}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton("⬅️ Back to Industries", callback_data="guided_search")])
    buttons.append([InlineKeyboardButton("✏️ Country not listed? Use Custom Search", callback_data="custom_search")])

    await query.edit_message_text(
        f"✅ *Industry:* {industry}\n\n"
        "🌍 *Pick a Country*\n\n"
        "_Don't see your country? Tap Custom Search below._",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    return PICK_COUNTRY


async def allcountry_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """User wants to search the entire country."""
    query = update.callback_query
    await query.answer()

    country = query.data.replace("allcountry_", "")
    settings = context.user_data["search_settings"]
    settings["country"] = country
    settings["state"] = ""
    settings["city"] = ""

    search_query = loc.build_country_search_query(settings["industry"], country)
    settings["query"] = search_query

    await query.edit_message_text(
        f"🔍 *Search Summary*\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"🏭 *Industry:* {settings['industry']}\n"
        f"🌍 *Country:* {country}\n"
        f"📍 *Area:* Entire country\n\n"
        f"🔎 *Query:* `{search_query}`\n\n"
        f"📊 How many leads?\n\n"
        f"_Send a number or tap a quick option:_",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("20 leads", callback_data="limit_20"),
             InlineKeyboardButton("50 leads", callback_data="limit_50")],
            [InlineKeyboardButton("100 leads", callback_data="limit_100"),
             InlineKeyboardButton("200 leads", callback_data="limit_200")],
            [InlineKeyboardButton("⬅️ Start Over", callback_data="new_search"),
             InlineKeyboardButton("❌ Cancel", callback_data="cancel")],
        ])
    )
    return SEARCH_LIMIT


async def state_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    state = query.data.replace("state_", "")
    settings = context.user_data["search_settings"]
    settings["state"] = state
    country = settings["country"]
    industry = settings["industry"]

    # Show city picker
    cities = loc.get_cities(country, state)
    buttons = []
    row = []
    for city in cities:
        row.append(InlineKeyboardButton(f"🏙️ {city}", callback_data=f"city_{city}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    # Add "Entire State" option
    buttons.insert(0, [InlineKeyboardButton(f"📍 All of {state}", callback_data=f"city_ALL_{state}")])
    buttons.append([InlineKeyboardButton("⬅️ Back to States", callback_data=f"country_{country}")])

    await query.edit_message_text(
        f"✅ *Industry:* {industry}\n"
        f"✅ *Country:* {country}\n"
        f"✅ *State:* {state}\n\n"
        "🏙️ *Pick a City*\n\n"
        "Or search the entire state.",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    return PICK_CITY


async def city_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    city_data = query.data.replace("city_", "")
    settings = context.user_data["search_settings"]

    if city_data.startswith("ALL_"):
        # Search entire state
        state = city_data.replace("ALL_", "")
        city = state  # Use state name as location
    else:
        city = city_data

    settings["city"] = city

    # Build search query
    search_query = loc.build_search_query(
        settings["industry"], city, settings["state"], settings["country"]
    )
    settings["query"] = search_query

    # Confirmation screen
    await query.edit_message_text(
        f"🔍 *Search Summary*\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"🏭 *Industry:* {settings['industry']}\n"
        f"🌍 *Country:* {settings['country']}\n"
        f"🏛️ *State:* {settings['state']}\n"
        f"🏙️ *City:* {city}\n\n"
        f"🔎 *Query:* `{search_query}`\n\n"
        f"📊 How many leads?\n\n"
        f"_Send a number or tap a quick option:_",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("20 leads", callback_data="limit_20"),
             InlineKeyboardButton("50 leads", callback_data="limit_50")],
            [InlineKeyboardButton("100 leads", callback_data="limit_100"),
             InlineKeyboardButton("200 leads", callback_data="limit_200")],
            [InlineKeyboardButton("⬅️ Start Over", callback_data="new_search"),
             InlineKeyboardButton("❌ Cancel", callback_data="cancel")],
        ])
    )
    return SEARCH_LIMIT


async def limit_button_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    limit = int(query.data.replace("limit_", ""))
    settings = context.user_data["search_settings"]
    settings["limit"] = limit

    await query.edit_message_text(
        f"🔍 *Query:* `{settings['query']}`\n"
        f"📊 *Limit:* {limit}\n\n"
        "Configure filters or start searching:",
        parse_mode="Markdown",
        reply_markup=search_settings_keyboard(settings)
    )
    return SEARCH_CONFIRM


async def help_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔍 How to Search", callback_data="help_search"),
         InlineKeyboardButton("📧 Email Finder", callback_data="help_emails")],
        [InlineKeyboardButton("💾 Exports", callback_data="help_exports"),
         InlineKeyboardButton("⏰ Scheduling", callback_data="help_schedule")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")],
    ])

    text = (
        "❓ *Trip Scrapper — Help Center*\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "Trip Scrapper finds business leads from Google Maps "
        "and extracts their contact info — phone, email, "
        "social media, ratings, and more.\n\n"
        "📌 *Quick Start:*\n"
        "1️⃣ Tap 🔍 *New Search*\n"
        "2️⃣ Pick an industry (or type custom)\n"
        "3️⃣ Select country → state → city\n"
        "4️⃣ Choose how many leads\n"
        "5️⃣ Export to Excel, CSV, or JSON\n\n"
        "Tap a topic below for more details:"
    )
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def help_search_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    text = (
        "🔍 *How to Search*\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "*Guided Search (Recommended):*\n"
        "Tap 🔍 New Search → Pick Industry + Location\n"
        "Select from 35+ industries and locations across "
        "10+ countries with indexed cities.\n\n"
        "*Custom Search:*\n"
        "Tap 🔍 New Search → Type Custom Query\n"
        "Write anything: `gyms near Lekki, Lagos`\n\n"
        "*Quick Command:*\n"
        "`/search restaurants in Lagos`\n"
        "`/search plumbers in London 50`\n\n"
        "*Filters available:*\n"
        "⭐ Minimum rating (0-5)\n"
        "📝 Minimum reviews (0, 5, 10, 25, 50, 100)\n"
        "📧 Toggle email finder on/off\n"
        "🔗 Toggle social link finder on/off\n"
        "📍 Location radius search"
    )
    await query.edit_message_text(text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⬅️ Back to Help", callback_data="help"),
             InlineKeyboardButton("🏠 Menu", callback_data="main_menu")]
        ]))


async def help_emails_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    text = (
        "📧 *Email & Social Finder*\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "After scraping Google Maps, Trip Scrapper visits "
        "each business website and scans for:\n\n"
        "📧 *Emails* — from homepage, /contact, /about pages\n"
        "📘 *Facebook* page links\n"
        "📸 *Instagram* profiles\n"
        "🐦 *Twitter/X* accounts\n"
        "💼 *LinkedIn* company pages\n"
        "🎵 *TikTok* profiles\n"
        "📺 *YouTube* channels\n\n"
        "💡 *Tips:*\n"
        "• Runs automatically during search\n"
        "• Uses 5 threads for speed\n"
        "• Filters junk/system emails\n"
        "• Tap 📧 Enrich Last to re-run on previous results"
    )
    await query.edit_message_text(text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⬅️ Back to Help", callback_data="help"),
             InlineKeyboardButton("🏠 Menu", callback_data="main_menu")]
        ]))


async def help_exports_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    text = (
        "💾 *Export Options*\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "After a search, tap an export button:\n\n"
        "📗 *Excel (.xlsx)*\n"
        "  Styled headers, color-coded fields,\n"
        "  auto-filters, summary sheet with stats\n\n"
        "📄 *CSV*\n"
        "  Clean data, ready for CRM import\n"
        "  Works with Google Sheets, HubSpot, etc.\n\n"
        "📦 *JSON*\n"
        "  Structured data for developers\n"
        "  and API integrations\n\n"
        "💡 *All exports include:*\n"
        "Name, address, phone, emails, website, "
        "rating, reviews, type, hours, social links, "
        "and GPS coordinates"
    )
    await query.edit_message_text(text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⬅️ Back to Help", callback_data="help"),
             InlineKeyboardButton("🏠 Menu", callback_data="main_menu")]
        ]))


async def help_schedule_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    text = (
        "⏰ *Scheduled Runs*\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Automate your lead scraping!\n\n"
        "1️⃣ Run a search\n"
        "2️⃣ Tap ⏰ Schedule\n"
        "3️⃣ Set interval (hours between runs)\n\n"
        "*Examples:*\n"
        "• `12` — twice a day\n"
        "• `24` — daily\n"
        "• `168` — weekly\n\n"
        "Bot automatically runs the search and "
        "sends you a CSV file when done.\n\n"
        "Use /schedules to view and cancel."
    )
    await query.edit_message_text(text, parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("⬅️ Back to Help", callback_data="help"),
             InlineKeyboardButton("🏠 Menu", callback_data="main_menu")]
        ]))


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Cancelled.", reply_markup=main_menu_keyboard())
    return ConversationHandler.END


async def cancel_conv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("❌ Cancelled.", reply_markup=main_menu_keyboard())
    return ConversationHandler.END


# ============================================================
# SCHEDULED RUNS CHECKER
# ============================================================

async def check_scheduled_runs(context: ContextTypes.DEFAULT_TYPE):
    """Background job: check and execute due scheduled runs."""
    due = db.get_due_schedules()
    for schedule in due:
        try:
            user_id = schedule["user_id"]
            query = schedule["query"]
            limit = schedule["limit_count"]
            filters = json.loads(schedule.get("filters", "{}"))

            # Scrape
            results = engine.scrape_google_maps(
                query=query, api_key=SERPAPI_KEY, limit=limit,
                min_rating=filters.get("min_rating", 0),
                min_reviews=filters.get("min_reviews", 0),
            )

            if results:
                results = engine.enrich_leads(results)
                results = engine.deduplicate(results)

                # Export to CSV
                filename = exports.auto_filename(query, "csv")
                filepath = str(DATA_DIR / filename)
                exports.export_csv(results, filepath)

                # Send to user
                emails_found = sum(1 for r in results if r.get("emails"))
                await context.bot.send_document(
                    int(user_id),
                    document=InputFile(open(filepath, "rb"), filename=filename),
                    caption=(
                        f"⏰ *Scheduled Run Complete*\n\n"
                        f"🔍 `{query}`\n"
                        f"📍 {len(results)} leads | 📧 {emails_found} emails"
                    ),
                    parse_mode="Markdown"
                )

                Path(filepath).unlink(missing_ok=True)

                # Log
                db.add_search_history(user_id, query, limit, len(results), emails_found, filters)

            db.update_schedule_last_run(schedule["id"])

        except Exception as e:
            logger.error(f"Scheduled run error (ID {schedule['id']}): {e}")
            db.update_schedule_last_run(schedule["id"])  # Don't retry forever


# ============================================================
# MAIN
# ============================================================

# ============================================================
# GOOGLE SHEETS EXPORT
# ============================================================

async def gsheets_export_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    results = context.user_data.get("last_results", [])
    if not results:
        await query.edit_message_text("❌ No results to export.", reply_markup=main_menu_keyboard())
        return

    user_id = uid(update)

    search_query = context.user_data.get("last_query", "leads")

    await query.edit_message_text(f"📊 Exporting {len(results)} leads to Google Sheets...")

    try:
        creds_file = os.getenv("GOOGLE_CREDS_FILE", "credentials.json")
        sheet_name = exports.auto_filename(search_query, "").rstrip(".")
        url = exports.export_google_sheets(results, sheet_name, creds_file)

        db.log_usage(user_id, "export", f"gsheets ({len(results)} leads)")

        await context.bot.send_message(
            update.effective_chat.id,
            f"✅ *Exported to Google Sheets!*\n\n"
            f"📊 [{sheet_name}]({url})\n"
            f"📍 {len(results)} leads",
            parse_mode="Markdown",
            reply_markup=export_keyboard()
        )
    except ImportError:
        await context.bot.send_message(
            update.effective_chat.id,
            "❌ Google Sheets not configured. Missing credentials file.",
            reply_markup=export_keyboard()
        )
    except Exception as e:
        logger.error(f"Google Sheets export error: {e}")
        await context.bot.send_message(
            update.effective_chat.id,
            f"❌ Google Sheets export failed: {e}",
            reply_markup=export_keyboard()
        )


# ============================================================
# USER PLAN MANAGEMENT
# ============================================================

async def plan_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's current plan and usage."""
    user_id = uid(update)
    plan = db.get_user_plan(user_id)
    searches_today = db.get_daily_search_count(user_id)
    exports_today = db.get_daily_export_count(user_id)

    plan_emoji = {"free": "🆓", "pro": "⭐", "unlimited": "👑"}

    text = (
        f"{plan_emoji.get(plan['key'], '📋')} *Your Plan: {plan['name']}*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🔍 Searches today: *{searches_today}* / {plan['daily_searches']}\n"
        f"📊 Max leads/search: *{plan['max_leads_per_search']}*\n"
        f"💾 Exports today: *{exports_today}* / {plan['exports_per_day']}\n"
        f"⏰ Schedules: *{plan['schedules']}*\n"
        f"📊 Google Sheets: {'✅' if plan['google_sheets'] else '❌'}\n\n"
    )

    if plan["key"] == "free":
        text += (
            "─── *Upgrade to Pro* ───\n\n"
            "⭐ 50 searches/day\n"
            "📊 100 leads per search\n"
            "⏰ 10 scheduled runs\n"
            "📊 Google Sheets export\n\n"
            "_Contact @admin to upgrade_"
        )

    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_menu_keyboard())


async def setplan_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command: /setplan <user_id> <plan> [days]"""
    # Simple admin check — you can change this to your user ID
    admin_ids = os.getenv("ADMIN_IDS", "").split(",")
    if uid(update) not in admin_ids:
        await update.message.reply_text("❌ Admin only.")
        return

    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Usage: /setplan <user\\_id> <free|pro|unlimited> [days]",
                                         parse_mode="Markdown")
        return

    target_user = args[0]
    plan_key = args[1]
    days = int(args[2]) if len(args) > 2 else 30

    if plan_key not in db.PLANS:
        await update.message.reply_text(f"❌ Invalid plan. Choose: {', '.join(db.PLANS.keys())}")
        return

    db.set_user_plan(target_user, plan_key, days)
    await update.message.reply_text(f"✅ Set user {target_user} to *{plan_key}* for {days} days.",
                                     parse_mode="Markdown")


# ============================================================
# INLINE MODE
# ============================================================

async def inline_query_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline queries: @botname restaurants in Lagos"""
    from telegram import InlineQueryResultArticle, InputTextMessageContent

    query_text = update.inline_query.query.strip()

    if not query_text or len(query_text) < 3:
        return

    if not SERPAPI_KEY:
        return

    # Quick search — limited to 5 results for inline
    try:
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, lambda: engine.scrape_google_maps(
            query=query_text,
            api_key=SERPAPI_KEY,
            limit=5,
        ))

        if not results:
            return

        # Score leads
        results = engine.score_all_leads(results)

        # Build inline results
        inline_results = []
        grade_emoji = {"A+": "🏆", "A": "🥇", "B": "🥈", "C": "🥉", "D": "⬜"}

        for i, r in enumerate(results[:5]):
            grade = r.get("lead_grade", "")
            g_em = grade_emoji.get(grade, "")

            desc_parts = []
            if r.get("rating"):
                desc_parts.append(f"⭐ {r['rating']}")
            if r.get("phone"):
                desc_parts.append(f"📞 {r['phone']}")
            if r.get("address"):
                desc_parts.append(f"📍 {r['address'][:40]}")
            description = " | ".join(desc_parts) or "No details"

            message_parts = [f"*{r['name']}* {g_em} {grade}"]
            if r.get("address"):
                message_parts.append(f"📍 {r['address']}")
            if r.get("phone"):
                message_parts.append(f"📞 {r['phone']}")
            if r.get("website"):
                message_parts.append(f"🌐 {r['website']}")
            message_parts.append(f"\n_Powered by Trip Scrapper_")

            inline_results.append(
                InlineQueryResultArticle(
                    id=str(i),
                    title=f"{g_em} {r['name']}",
                    description=description,
                    input_message_content=InputTextMessageContent(
                        "\n".join(message_parts),
                        parse_mode="Markdown"
                    ),
                )
            )

        await update.inline_query.answer(inline_results, cache_time=300)

    except Exception as e:
        logger.error(f"Inline query error: {e}")


# ============================================================
# MAIN
# ============================================================

def main():
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN":
        print("❌ Set BOT_TOKEN!")
        return
    if not SERPAPI_KEY:
        print("⚠️ SERPAPI_KEY not set — bot will inform users.")

    app = Application.builder().token(BOT_TOKEN).build()

    # Conversation handler for interactive search
    search_conv = ConversationHandler(
        entry_points=[
            CommandHandler("search", search_cmd),
            CallbackQueryHandler(new_search_callback, pattern="^new_search$"),
        ],
        states={
            PICK_INDUSTRY: [
                CallbackQueryHandler(guided_search_callback, pattern="^guided_search$"),
                CallbackQueryHandler(custom_search_callback, pattern="^custom_search$"),
                CallbackQueryHandler(industry_picked, pattern=r"^ind_"),
                CallbackQueryHandler(main_menu_callback, pattern="^main_menu$"),
                CallbackQueryHandler(cancel_conv, pattern="^cancel$"),
            ],
            PICK_COUNTRY: [
                CallbackQueryHandler(country_picked, pattern=r"^country_"),
                CallbackQueryHandler(guided_search_callback, pattern="^guided_search$"),
                CallbackQueryHandler(cancel_conv, pattern="^cancel$"),
            ],
            PICK_STATE: [
                CallbackQueryHandler(state_picked, pattern=r"^state_"),
                CallbackQueryHandler(allcountry_picked, pattern=r"^allcountry_"),
                CallbackQueryHandler(back_to_countries, pattern="^guided_search_countries$"),
                CallbackQueryHandler(country_picked, pattern=r"^country_"),
                CallbackQueryHandler(cancel_conv, pattern="^cancel$"),
            ],
            PICK_CITY: [
                CallbackQueryHandler(city_picked, pattern=r"^city_"),
                CallbackQueryHandler(country_picked, pattern=r"^country_"),
                CallbackQueryHandler(cancel_conv, pattern="^cancel$"),
            ],
            CUSTOM_QUERY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, custom_query_received),
            ],
            SEARCH_QUERY: [MessageHandler(filters.TEXT & ~filters.COMMAND, search_query_received)],
            SEARCH_LIMIT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, search_limit_received),
                CallbackQueryHandler(limit_button_picked, pattern=r"^limit_\d+$"),
                CallbackQueryHandler(new_search_callback, pattern="^new_search$"),
                CallbackQueryHandler(cancel_conv, pattern="^cancel$"),
            ],
            SEARCH_CONFIRM: [CallbackQueryHandler(filter_callback)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
            CallbackQueryHandler(cancel_conv, pattern="^cancel$"),
        ],
        allow_reentry=True,
    )

    # Save search conversation
    save_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(save_search_callback, pattern="^save_search$")],
        states={
            SAVE_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_name_received)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Schedule conversation
    schedule_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(schedule_search_callback, pattern="^schedule_search$")],
        states={
            SCHEDULE_INTERVAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, schedule_interval_received)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Register handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("history", history_cmd))
    app.add_handler(CommandHandler("saved", saved_cmd))
    app.add_handler(CommandHandler("schedules", schedules_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("plan", plan_cmd))
    app.add_handler(CommandHandler("setplan", setplan_cmd))

    app.add_handler(search_conv)
    app.add_handler(save_conv)
    app.add_handler(schedule_conv)

    # Callback handlers
    app.add_handler(CallbackQueryHandler(export_callback, pattern="^export_(xlsx|csv|json)$"))
    app.add_handler(CallbackQueryHandler(gsheets_export_callback, pattern="^export_gsheets$"))
    app.add_handler(CallbackQueryHandler(history_callback, pattern="^history$"))
    app.add_handler(CallbackQueryHandler(saved_callback, pattern="^saved$"))
    app.add_handler(CallbackQueryHandler(schedules_callback, pattern="^schedules$"))
    app.add_handler(CallbackQueryHandler(stats_callback, pattern="^stats$"))
    app.add_handler(CallbackQueryHandler(enrich_callback, pattern="^enrich_last$"))
    app.add_handler(CallbackQueryHandler(main_menu_callback, pattern="^main_menu$"))
    app.add_handler(CallbackQueryHandler(help_callback, pattern="^help$"))
    app.add_handler(CallbackQueryHandler(help_search_callback, pattern="^help_search$"))
    app.add_handler(CallbackQueryHandler(help_emails_callback, pattern="^help_emails$"))
    app.add_handler(CallbackQueryHandler(help_exports_callback, pattern="^help_exports$"))
    app.add_handler(CallbackQueryHandler(help_schedule_callback, pattern="^help_schedule$"))
    app.add_handler(CallbackQueryHandler(run_saved_callback, pattern=r"^run_saved_\d+$"))
    app.add_handler(CallbackQueryHandler(del_saved_callback, pattern=r"^del_saved_\d+$"))
    app.add_handler(CallbackQueryHandler(cancel_sched_callback, pattern=r"^cancel_sched_\d+$"))

    # Scheduled job: check for due runs every 60 seconds
    app.job_queue.run_repeating(check_scheduled_runs, interval=60, first=10)

    # Inline mode
    from telegram.ext import InlineQueryHandler
    app.add_handler(InlineQueryHandler(inline_query_handler))

    # Set commands
    async def post_init(app):
        await app.bot.set_my_commands([
            BotCommand("start", "Main menu"),
            BotCommand("search", "Search Google Maps"),
            BotCommand("history", "Search history"),
            BotCommand("saved", "Saved searches"),
            BotCommand("schedules", "Scheduled runs"),
            BotCommand("stats", "Usage dashboard"),
            BotCommand("plan", "View your plan & limits"),
            BotCommand("help", "Help center"),
        ])

    app.post_init = post_init

    print("⚡ Trip Scrapper is running!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
