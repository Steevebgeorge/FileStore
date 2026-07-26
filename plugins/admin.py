import asyncio
import os
import random
import sys
import time
from pyrogram import Client, filters, __version__
from pyrogram.enums import ParseMode, ChatAction, ChatMemberStatus, ChatType
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, ReplyKeyboardMarkup, ChatMemberUpdated, ChatPermissions
from pyrogram.errors.exceptions.bad_request_400 import UserNotParticipant, InviteHashEmpty, ChatAdminRequired, PeerIdInvalid, UserIsBlocked, InputUserDeactivated
from bot import Bot
from config import *
from helper_func import *
from database.database import *



# Commands for adding admins by owner
@Bot.on_message(filters.command('add_admin') & filters.private & filters.user(OWNER_ID))
async def add_admins(client: Client, message: Message):
    pro = await message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    check = 0
    admin_ids = await db.get_all_admins()
    admins = message.text.split()[1:]

    reply_markup = InlineKeyboardMarkup([[InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]])

    if not admins:
        return await pro.edit(
            "<b>You need to provide user ID(s) to add as admin.</b>\n\n"
            "<b>Usage:</b>\n"
            "<code>/add_admin [user_id]</code> — Add one or more user IDs\n\n"
            "<b>Example:</b>\n"
            "<code>/add_admin 1234567890 9876543210</code>",
            reply_markup=reply_markup
        )

    admin_list = ""
    for id in admins:
        try:
            id = int(id)
        except:
            admin_list += f"<blockquote><b>Invalid ID: <code>{id}</code></b></blockquote>\n"
            continue

        if id in admin_ids:
            admin_list += f"<blockquote><b>ID <code>{id}</code> already exists.</b></blockquote>\n"
            continue

        id = str(id)
        if id.isdigit() and len(id) == 10:
            admin_list += f"<b><blockquote>(ID: <code>{id}</code>) added.</blockquote></b>\n"
            check += 1
        else:
            admin_list += f"<blockquote><b>Invalid ID: <code>{id}</code></b></blockquote>\n"

    if check == len(admins):
        for id in admins:
            await db.add_admin(int(id))
        await pro.edit(f"<b>✅ Admin(s) added successfully:</b>\n\n{admin_list}", reply_markup=reply_markup)
    else:
        await pro.edit(
            f"<b>❌ Some errors occurred while adding admins:</b>\n\n{admin_list.strip()}\n\n"
            "<b><i>Please check and try again.</i></b>",
            reply_markup=reply_markup
        )


@Bot.on_message(filters.command('deladmin') & filters.private & filters.user(OWNER_ID))
async def delete_admins(client: Client, message: Message):
    pro = await message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    admin_ids = await db.get_all_admins()
    admins = message.text.split()[1:]

    reply_markup = InlineKeyboardMarkup([[InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]])

    if not admins:
        return await pro.edit(
            "<b>Please provide valid admin ID(s) to remove.</b>\n\n"
            "<b>Usage:</b>\n"
            "<code>/deladmin [user_id]</code> — Remove specific IDs\n"
            "<code>/deladmin all</code> — Remove all admins",
            reply_markup=reply_markup
        )

    if len(admins) == 1 and admins[0].lower() == "all":
        if admin_ids:
            for id in admin_ids:
                await db.del_admin(id)
            ids = "\n".join(f"<blockquote><code>{admin}</code> ✅</blockquote>" for admin in admin_ids)
            return await pro.edit(f"<b>⛔️ All admin IDs have been removed:</b>\n{ids}", reply_markup=reply_markup)
        else:
            return await pro.edit("<b><blockquote>No admin IDs to remove.</blockquote></b>", reply_markup=reply_markup)

    if admin_ids:
        passed = ''
        for admin_id in admins:
            try:
                id = int(admin_id)
            except:
                passed += f"<blockquote><b>Invalid ID: <code>{admin_id}</code></b></blockquote>\n"
                continue

            if id in admin_ids:
                await db.del_admin(id)
                passed += f"<blockquote><code>{id}</code> ✅ Removed</blockquote>\n"
            else:
                passed += f"<blockquote><b>ID <code>{id}</code> not found in admin list.</b></blockquote>\n"

        await pro.edit(f"<b>⛔️ Admin removal result:</b>\n\n{passed}", reply_markup=reply_markup)
    else:
        await pro.edit("<b><blockquote>No admin IDs available to delete.</blockquote></b>", reply_markup=reply_markup)


@Bot.on_message(filters.command('admins') & filters.private & admin)
async def get_admins(client: Client, message: Message):
    pro = await message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    admin_ids = await db.get_all_admins()

    if not admin_ids:
        admin_list = "<b><blockquote>❌ No admins found.</blockquote></b>"
    else:
        admin_list = "\n".join(f"<b><blockquote>ID: <code>{id}</code></blockquote></b>" for id in admin_ids)

    reply_markup = InlineKeyboardMarkup([[InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]])
    await pro.edit(f"<b>⚡ Current Admin List:</b>\n\n{admin_list}", reply_markup=reply_markup)


# ───────────────────────────────────────────────────────────────────────────────
# TRENDING MANAGEMENT
# ───────────────────────────────────────────────────────────────────────────────

@Bot.on_message(filters.command('trending') & filters.private & admin)
async def trending_admin_menu(client: Client, message: Message):
    pro = await message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    
    from utils.trending_db import list_trending
    from utils.series_db import get_series_by_title
    
    trending_items = await list_trending(enabled_only=False)
    
    lines = ["<b>🔥 Trending Management</b>\n\n"]
    
    if not trending_items:
        lines.append("<b>No trending series configured.</b>")
    else:
        for i, item in enumerate(trending_items, 1):
            title_lower = item["title_lower"]
            enabled = "✅" if item.get("enabled", True) else "❌"
            position = item.get("position", 0)
            lines.append(f"{i}. {enabled} <code>{title_lower}</code> (Pos: {position})")
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add to Trending", callback_data="trending_add")],
        [InlineKeyboardButton("🔄 Refresh List", callback_data="trending_refresh")],
        [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
    ])
    
    text = "\n".join(lines)
    await pro.edit(text, reply_markup=keyboard)


@Bot.on_callback_query(filters.regex(r"^trending_") & admin)
async def trending_admin_callback(client: Client, query: CallbackQuery):
    data = query.data
    from utils.trending_db import list_trending, get_trending_by_title, save_trending, toggle_trending_enabled, remove_trending
    from utils.series_db import get_series_by_title
    
    pro = await query.message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    
    if data == "trending_refresh":
        trending_items = await list_trending(enabled_only=False)
        
        lines = ["<b>🔥 Trending Management</b>\n\n"]
        if not trending_items:
            lines.append("<b>No trending series configured.</b>")
        else:
            for i, item in enumerate(trending_items, 1):
                title_lower = item["title_lower"]
                enabled = "✅" if item.get("enabled", True) else "❌"
                position = item.get("position", 0)
                lines.append(f"{i}. {enabled} <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Trending", callback_data="trending_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="trending_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        
        await pro.delete()
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        await query.answer()
        return
    
    if data == "trending_add":
        # Show search interface
        await pro.delete()
        search_msg = await query.message.edit_text(
            "<b>🔍 Search for a series to add to Trending:</b>\n\n"
            "<i>Send the series title (e.g., Game of Thrones)</i>",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("« Back", callback_data="trending_back")]
            ])
        )
        # Store pending action
        from utils.series_db import list_all_series
        series_list = await list_all_series()
        
        # Store search context in user session (simplified: store in temp dict)
        # For production, use a proper session store
        if not hasattr(client, '_trending_pending'):
            client._trending_pending = {}
        client._trending_pending[query.from_user.id] = {
            'action': 'add',
            'message_id': search_msg.id
        }
        return
    
    if data == "trending_back":
        # Show trending menu again
        trending_items = await list_trending(enabled_only=False)
        lines = ["<b>🔥 Trending Management</b>\n\n"]
        if not trending_items:
            lines.append("<b>No trending series configured.</b>")
        else:
            for i, item in enumerate(trending_items, 1):
                title_lower = item["title_lower"]
                enabled = "✅" if item.get("enabled", True) else "❌"
                position = item.get("position", 0)
                lines.append(f"{i}. {enabled} <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Trending", callback_data="trending_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="trending_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await pro.delete()
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        await query.answer()
        return
    
    # Handle add from command
    if data.startswith("trending_add_"):
        title_lower = data.replace("trending_add_", "").strip()
        series = await get_series_by_title(title_lower)
        
        if not series:
            await pro.edit_text("<b>❌ Series not found!</b>")
            return
        
        existing = await get_trending_by_title(title_lower)
        if existing:
            await pro.edit_text(f"<b>⚠️ Already trending: <code>{title_lower}</code></b>")
            return
        
        # Get max position
        all_trending = await list_trending(enabled_only=False)
        max_pos = max((item.get("position", 0) for item in all_trending), default=0)
        
        await save_trending(title_lower, position=max_pos + 1, enabled=True)
        await pro.edit_text(f"<b>✅ Added to trending: <code>{title_lower}</code></b>")
        await query.answer()
        return
    
    if data.startswith("trending_delete_"):
        title_lower = data.replace("trending_delete_", "").strip()
        await remove_trending(title_lower)
        await query.answer("✅ Removed from trending")
        
        # Refresh list
        trending_items = await list_trending(enabled_only=False)
        lines = ["<b>🔥 Trending Management</b>\n\n"]
        if not trending_items:
            lines.append("<b>No trending series configured.</b>")
        else:
            for i, item in enumerate(trending_items, 1):
                title_lower = item["title_lower"]
                enabled = "✅" if item.get("enabled", True) else "❌"
                position = item.get("position", 0)
                lines.append(f"{i}. {enabled} <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Trending", callback_data="trending_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="trending_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        return
    
    if data.startswith("trending_toggle_"):
        title_lower = data.replace("trending_toggle_", "").strip()
        await toggle_trending_enabled(title_lower)
        await query.answer()
        
        # Refresh list
        trending_items = await list_trending(enabled_only=False)
        lines = ["<b>🔥 Trending Management</b>\n\n"]
        if not trending_items:
            lines.append("<b>No trending series configured.</b>")
        else:
            for i, item in enumerate(trending_items, 1):
                title_lower = item["title_lower"]
                enabled = "✅" if item.get("enabled", True) else "❌"
                position = item.get("position", 0)
                lines.append(f"{i}. {enabled} <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Trending", callback_data="trending_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="trending_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        return
    
    if data.startswith("trending_move_"):
        parts = data.split("_")
        title_lower = parts[2]
        direction = parts[3]  # up or down
        
        trending_items = await list_trending(enabled_only=False)
        items_dict = {item["title_lower"]: item for item in trending_items}
        
        if title_lower not in items_dict:
            await query.answer("❌ Item not found")
            return
        
        current_pos = items_dict[title_lower].get("position", 0)
        
        if direction == "up":
            # Find item with position just below
            for item in trending_items:
                if item.get("position", 0) < current_pos:
                    other_pos = item.get("position", 0)
                    await save_trending(item["title_lower"], position=current_pos)
                    await save_trending(title_lower, position=other_pos)
                    break
        else:  # down
            # Find item with position just above
            for item in reversed(trending_items):
                if item.get("position", 0) > current_pos:
                    other_pos = item.get("position", 0)
                    await save_trending(item["title_lower"], position=current_pos)
                    await save_trending(title_lower, position=other_pos)
                    break
        
        # Refresh list
        trending_items = await list_trending(enabled_only=False)
        lines = ["<b>🔥 Trending Management</b>\n\n"]
        if not trending_items:
            lines.append("<b>No trending series configured.</b>")
        else:
            for i, item in enumerate(trending_items, 1):
                title_lower = item["title_lower"]
                enabled = "✅" if item.get("enabled", True) else "❌"
                position = item.get("position", 0)
                lines.append(f"{i}. {enabled} <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Trending", callback_data="trending_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="trending_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        await query.answer()
        return
    
    await query.answer()


# ───────────────────────────────────────────────────────────────────────────────
# LATEST UPLOADS MANAGEMENT
# ───────────────────────────────────────────────────────────────────────────────

@Bot.on_message(filters.command('latest') & filters.private & admin)
async def latest_admin_menu(client: Client, message: Message):
    pro = await message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    
    from utils.latest_db import list_latest
    from utils.series_db import get_series_by_title
    
    latest_items = await list_latest()
    
    lines = ["<b>🆕 Latest Uploads Management</b>\n\n"]
    
    if not latest_items:
        lines.append("<b>No latest uploads configured.</b>")
    else:
        for i, item in enumerate(latest_items, 1):
            title_lower = item["title_lower"]
            position = item.get("position", 0)
            lines.append(f"{i}. <code>{title_lower}</code> (Pos: {position})")
    
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add to Latest", callback_data="latest_add")],
        [InlineKeyboardButton("🔄 Refresh List", callback_data="latest_refresh")],
        [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
    ])
    
    text = "\n".join(lines)
    await pro.edit(text, reply_markup=keyboard)


@Bot.on_callback_query(filters.regex(r"^latest_") & admin)
async def latest_admin_callback(client: Client, query: CallbackQuery):
    data = query.data
    from utils.latest_db import list_latest, get_latest_by_title, save_latest, remove_latest
    from utils.series_db import get_series_by_title
    
    pro = await query.message.reply("<b><i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ..</i></b>", quote=True)
    
    if data == "latest_refresh":
        latest_items = await list_latest()
        
        lines = ["<b>🆕 Latest Uploads Management</b>\n\n"]
        if not latest_items:
            lines.append("<b>No latest uploads configured.</b>")
        else:
            for i, item in enumerate(latest_items, 1):
                title_lower = item["title_lower"]
                position = item.get("position", 0)
                lines.append(f"{i}. <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Latest", callback_data="latest_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="latest_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        
        await pro.delete()
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        await query.answer()
        return
    
    if data == "latest_add":
        # Show search interface
        await pro.delete()
        search_msg = await query.message.edit_text(
            "<b>🔍 Search for a series to add to Latest Uploads:</b>\n\n"
            "<i>Send the series title (e.g., Breaking Bad)</i>",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("« Back", callback_data="latest_back")]
            ])
        )
        # Store pending action
        if not hasattr(client, '_latest_pending'):
            client._latest_pending = {}
        client._latest_pending[query.from_user.id] = {
            'action': 'add',
            'message_id': search_msg.id
        }
        return
    
    if data == "latest_back":
        # Show latest menu again
        latest_items = await list_latest()
        lines = ["<b>🆕 Latest Uploads Management</b>\n\n"]
        if not latest_items:
            lines.append("<b>No latest uploads configured.</b>")
        else:
            for i, item in enumerate(latest_items, 1):
                title_lower = item["title_lower"]
                position = item.get("position", 0)
                lines.append(f"{i}. <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Latest", callback_data="latest_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="latest_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await pro.delete()
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        await query.answer()
        return
    
    # Handle add from command
    if data.startswith("latest_add_"):
        title_lower = data.replace("latest_add_", "").strip()
        series = await get_series_by_title(title_lower)
        
        if not series:
            await pro.edit_text("<b>❌ Series not found!</b>")
            return
        
        existing = await get_latest_by_title(title_lower)
        if existing:
            await pro.edit_text(f"<b>⚠️ Already in latest: <code>{title_lower}</code></b>")
            return
        
        # Get max position
        all_latest = await list_latest()
        max_pos = max((item.get("position", 0) for item in all_latest), default=0)
        
        await save_latest(title_lower, position=max_pos + 1)
        await pro.edit_text(f"<b>✅ Added to latest uploads: <code>{title_lower}</code></b>")
        await query.answer()
        return
    
    if data.startswith("latest_delete_"):
        title_lower = data.replace("latest_delete_", "").strip()
        await remove_latest(title_lower)
        await query.answer("✅ Removed from latest uploads")
        
        # Refresh list
        latest_items = await list_latest()
        lines = ["<b>🆕 Latest Uploads Management</b>\n\n"]
        if not latest_items:
            lines.append("<b>No latest uploads configured.</b>")
        else:
            for i, item in enumerate(latest_items, 1):
                title_lower = item["title_lower"]
                position = item.get("position", 0)
                lines.append(f"{i}. <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Latest", callback_data="latest_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="latest_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        return
    
    if data.startswith("latest_move_"):
        parts = data.split("_")
        title_lower = parts[2]
        direction = parts[3]  # up or down
        
        latest_items = await list_latest()
        items_dict = {item["title_lower"]: item for item in latest_items}
        
        if title_lower not in items_dict:
            await query.answer("❌ Item not found")
            return
        
        current_pos = items_dict[title_lower].get("position", 0)
        
        if direction == "up":
            # Find item with position just below
            for item in latest_items:
                if item.get("position", 0) < current_pos:
                    other_pos = item.get("position", 0)
                    await save_latest(item["title_lower"], position=current_pos)
                    await save_latest(title_lower, position=other_pos)
                    break
        else:  # down
            # Find item with position just above
            for item in reversed(latest_items):
                if item.get("position", 0) > current_pos:
                    other_pos = item.get("position", 0)
                    await save_latest(item["title_lower"], position=current_pos)
                    await save_latest(title_lower, position=other_pos)
                    break
        
        # Refresh list
        latest_items = await list_latest()
        lines = ["<b>🆕 Latest Uploads Management</b>\n\n"]
        if not latest_items:
            lines.append("<b>No latest uploads configured.</b>")
        else:
            for i, item in enumerate(latest_items, 1):
                title_lower = item["title_lower"]
                position = item.get("position", 0)
                lines.append(f"{i}. <code>{title_lower}</code> (Pos: {position})")
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add to Latest", callback_data="latest_add")],
            [InlineKeyboardButton("🔄 Refresh List", callback_data="latest_refresh")],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close")]
        ])
        await query.message.edit_text("\n".join(lines), reply_markup=keyboard)
        await query.answer()
        return
    
    await query.answer()
