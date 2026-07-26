from pyrogram import Client, filters
from bot import Bot
from config import *
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from database.database import *
from utils.series_db import get_series_by_title, list_all_series
from utils.trending_db import list_trending
from utils.latest_db import list_latest

@Bot.on_callback_query(filters.regex(r"^(help|about|start|close|rfs_ch_|rfs_toggle_|fsub_back|show_trending|show_latest)") & ~filters.regex(r"^(season:|backtoseasons:|showseries:|groupseries:|showgroup:)"))
async def cb_handler(client: Bot, query: CallbackQuery):
    data = query.data

    if data == "help":
        await query.message.edit_text(
            text=HELP_TXT.format(first=query.from_user.first_name),
            disable_web_page_preview=True,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton('ʜᴏᴍᴇ', callback_data='start'),
                 InlineKeyboardButton("ᴄʟᴏꜱᴇ", callback_data='close')]
            ])
        )

    elif data == "about":
        await query.message.edit_text(
            text=ABOUT_TXT,
            disable_web_page_preview=True,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("Contact Admin", url="https://t.me/S_B_G01")],
                [InlineKeyboardButton("ʜᴏᴍᴇ", callback_data="start"),
                 InlineKeyboardButton("ᴄʟᴏꜱᴇ", callback_data="close")]
            ])
        )

    elif data == "start":
        await query.message.edit_text(
            text=START_MSG.format(first=query.from_user.first_name),
            disable_web_page_preview=True,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("ᴀʙᴏᴜᴛ", callback_data="about")]
            ])
        )

    elif data == "show_trending":
        await handle_show_trending(client, query)

    elif data == "show_latest":
        await handle_show_latest(client, query)

    elif data == "close":
        await query.message.delete()
        try:
            await query.message.reply_to_message.delete()
        except:
            pass

    elif data.startswith("rfs_ch_"):
        cid = int(data.split("_")[2])
        try:
            chat = await client.get_chat(cid)
            mode = await db.get_channel_mode(cid)
            status = "🟢 ᴏɴ" if mode == "on" else "🔴 ᴏғғ"
            new_mode = "ᴏғғ" if mode == "on" else "on"
            buttons = [
                [InlineKeyboardButton(f"ʀᴇǫ ᴍᴏᴅᴇ {'OFF' if mode == 'on' else 'ON'}", callback_data=f"rfs_toggle_{cid}_{new_mode}")],
                [InlineKeyboardButton("‹ ʙᴀᴄᴋ", callback_data="fsub_back")]
            ]
            await query.message.edit_text(
                f"Channel: {chat.title}\nCurrent Force-Sub Mode: {status}",
                reply_markup=InlineKeyboardMarkup(buttons)
            )
        except Exception:
            await query.answer("Failed to fetch channel info", show_alert=True)

    elif data.startswith("rfs_toggle_"):
        parts = data.split("_")
        cid = int(parts[2])
        action = parts[3]
        mode = "on" if action == "on" else "off"

        await db.set_channel_mode(cid, mode)
        await query.answer(f"Force-Sub set to {'ON' if mode == 'on' else 'OFF'}")

        chat = await client.get_chat(cid)
        status = "🟢 ON" if mode == "on" else "🔴 OFF"
        new_mode = "off" if mode == "on" else "on"
        buttons = [
            [InlineKeyboardButton(f"ʀᴇǫ ᴍᴏᴅᴇ {'OFF' if mode == 'on' else 'ON'}", callback_data=f"rfs_toggle_{cid}_{new_mode}")],
            [InlineKeyboardButton("‹ ʙᴀᴄᴋ", callback_data="fsub_back")]
        ]
        await query.message.edit_text(
            f"Channel: {chat.title}\nCurrent Force-Sub Mode: {status}",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

    elif data == "fsub_back":
        channels = await db.show_channels()
        buttons = []
        for cid in channels:
            try:
                chat = await client.get_chat(cid)
                mode = await db.get_channel_mode(cid)
                status = "🟢" if mode == "on" else "🔴"
                buttons.append([InlineKeyboardButton(f"{status} {chat.title}", callback_data=f"rfs_ch_{cid}")])
            except:
                continue

        await query.message.edit_text(
            "sᴇʟᴇᴄᴛ ᴀ ᴄʜᴀɴɴᴇʟ ᴛᴏ ᴛᴏɢɢʟᴇ ɪᴛs ғᴏʀᴄᴇ-sᴜʙ ᴍᴏᴅᴇ:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )


async def handle_show_trending(client: Bot, query: CallbackQuery):
    """Handle /trending callback from start button."""
    trending_items = await list_trending(enabled_only=True)
    
    if not trending_items:
        return await query.answer("🔥 No trending series found. Ask the admin to add some!", show_alert=True)
    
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
        return await query.answer("🔥 Trending list is empty. Ask the admin to add some series!", show_alert=True)
    
    await query.answer()
    await query.message.edit_text(
        "<b>🔥 Trending Series</b>\n\nSelect a series to view details:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def handle_show_latest(client: Bot, query: CallbackQuery):
    """Handle /latest callback from start button."""
    latest_items = await list_latest()
    
    if not latest_items:
        return await query.answer("🆕 No latest uploads found. Ask the admin to add some!", show_alert=True)
    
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
        return await query.answer("🆕 Latest uploads list is empty. Ask the admin to add some series!", show_alert=True)
    
    await query.answer()
    await query.message.edit_text(
        "<b>🆕 Latest Uploads</b>\n\nSelect a series to view details:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )