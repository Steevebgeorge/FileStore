"""
User-facing handlers for /trending and /latest commands.
These display trending and latest uploads content using existing navigation logic.
"""

import logging
from typing import Optional

from pyrogram import Client, filters
from pyrogram.types import Message, CallbackQuery

from utils.series_db import get_series_by_title, list_all_series
from utils.trending_db import list_trending, remove_trending, get_trending_by_title, save_trending, toggle_trending_enabled
from utils.latest_db import list_latest, remove_latest, get_latest_by_title, save_latest
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

logger = logging.getLogger(__name__)

# Temporary state for admin actions
_pending_trending_remove: dict[int, str] = {}
_pending_latest_remove: dict[int, str] = {}


# ───────────────────────────────────────────────────────────────────────────────
# Trending handlers
# ───────────────────────────────────────────────────────────────────────────────

async def show_trending_list(app: Client, message: Message):
    """Display the trending list for the user."""
    trending_items = await list_trending(enabled_only=True)
    
    if not trending_items:
        return await message.reply_text(
            "🔥 No trending series found. Ask the admin to add some!",
            reply_to_message_id=message.id
        )
    
    # Build list with inline keyboard for series selection
    keyboard = []
    temp_row = []
    for item in trending_items:
        title_lower = item["title_lower"]
        series = await get_series_by_title(title_lower)
        if series:
            title = series.get("title", title_lower)
            temp_row.append(InlineKeyboardButton(
                text=title,
                callback_data=f"showseries:{title_lower}"
            ))
            # Add row with 2 buttons per row
            if len(temp_row) == 2:
                keyboard.append(temp_row)
                temp_row = []
    # Add remaining button if any
    if temp_row:
        keyboard.append(temp_row)
    
    if not keyboard:
        return await message.reply_text(
            "🔥 Trending list is empty. Ask the admin to add some series!",
            reply_to_message_id=message.id
        )
    
    text = "<b>🔥 Trending Series</b>\n\nSelect a series to view details:"
    
    await message.reply_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        reply_to_message_id=message.id
    )


async def show_latest_list(app: Client, message: Message):
    """Display the latest uploads list for the user."""
    latest_items = await list_latest()
    
    if not latest_items:
        return await message.reply_text(
            "🆕 No latest uploads found. Ask the admin to add some!",
            reply_to_message_id=message.id
        )
    
    # Build list with inline keyboard for series selection
    keyboard = []
    temp_row = []
    for item in latest_items:
        title_lower = item["title_lower"]
        series = await get_series_by_title(title_lower)
        if series:
            title = series.get("title", title_lower)
            temp_row.append(InlineKeyboardButton(
                text=title,
                callback_data=f"showseries:{title_lower}"
            ))
            # Add row with 2 buttons per row
            if len(temp_row) == 2:
                keyboard.append(temp_row)
                temp_row = []
    # Add remaining button if any
    if temp_row:
        keyboard.append(temp_row)
    
    if not keyboard:
        return await message.reply_text(
            "🆕 Latest uploads list is empty. Ask the admin to add some series!",
            reply_to_message_id=message.id
        )
    
    text = "<b>🆕 Latest Uploads</b>\n\nSelect a series to view details:"
    
    await message.reply_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        reply_to_message_id=message.id
    )


def register_trending(app: Client) -> None:
    """Register trending and latest upload handlers."""
    
    @app.on_message(filters.command("trending") & filters.private)
    async def trending_handler(client: Client, message: Message):
        await show_trending_list(client, message)
    
    @app.on_message(filters.command("latest") & filters.private)
    async def latest_handler(client: Client, message: Message):
        await show_latest_list(client, message)


