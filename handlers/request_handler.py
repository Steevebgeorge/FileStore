# from pyrogram import Client, filters
# from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
# from config import LOG_CHANNEL_ID, ADMIN_IDS
# from utils.request_db import save_request, can_request, set_request_timestamp

# def register_request_handler(app: Client):
#     @app.on_message(filters.text & filters.private & filters.regex(r"^#request\s+(.+)"))
#     async def handle_request(_, message: Message):
#         keyword = message.text.split(None, 1)[1].strip()
#         user = message.from_user
#         user_id = user.id
#         name = user.first_name or "No Name"
#         username = f"@{user.username}" if user.username else "No Username"

#         # 24-hour cooldown check
#         if not await can_request(user_id):
#             return await message.reply_text("⏳ You can only send 1 request every 24 hours. Please try again later.")

#         # Mark this request time
#         await set_request_timestamp(user_id)

#         # Caption to send to admin log channel
#         caption = (
#             f"📥 **New Request:**\n"
#             f"🔹 **Keyword:** `{keyword}`\n"
#             f"👤 **From:** {name} ({username})\n"
#             f"📌 **Status:** Pending"
#         )

#         # Admin-only buttons
#         buttons = InlineKeyboardMarkup([
#             [
#                 InlineKeyboardButton("✅ Add to Queue", callback_data=f"queue_{keyword}"),
#                 InlineKeyboardButton("📤 Uploaded", callback_data=f"uploaded_{keyword}"),
#                 InlineKeyboardButton("❌ Rejected", callback_data=f"rejected_{keyword}")
#             ]
#         ])

#         # Send to log channel
#         sent = await app.send_message(
#             chat_id=LOG_CHANNEL_ID,
#             text=caption,
#             reply_markup=buttons
#         )

#         # Save request to DB
#         await save_request(
#             keyword=keyword,
#             user_id=user_id,
#             name=name,
#             username=username,
#             message_id=sent.id,
#             chat_id=sent.chat.id
#         )

#         # Acknowledge to user
#         await message.reply_text("✅ Your request has been sent to the admin.")



# handlers/request_handler.py
from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from config import LOG_CHANNEL_ID
from utils.request_db import save_request, set_log_message, can_request
from datetime import datetime

# In-memory store: user_id → step ("awaiting_title" or "awaiting_year")
pending_requests = {}


def register_request_handler(app: Client):

    # ── Step 1: User taps "Request Upload" button ─────────────────────────────
    @app.on_callback_query(filters.regex(r"^make_request$"))
    async def on_make_request(client, query: CallbackQuery):
        user_id = query.from_user.id

        # Cooldown check
        if not await can_request(user_id):
            return await query.answer(
                "⏳ You can only send 1 request every 24 hours.",
                show_alert=True
            )

        # Ask for title
        pending_requests[user_id] = {"step": "awaiting_title"}
        await query.message.reply_text(
            "📝 <b>Step 1/2 — Title</b>\n\n"
            "Send the <b>title</b> of the series/movie you want.\n"
            "Example: <code>Game of Thrones</code>"
        )
        await query.answer()

    # ── Step 2 & 3: Collect title → year → submit ─────────────────────────────
    @app.on_message(filters.private & filters.text & ~filters.command([
        "start", "addseries", "listseries", "delseries", "editseries",
        "addgroup", "listgroups", "delgroup", "editgroup",
        "gfilter", "viewfilters", "delfilter", "addkeyword", "delkeyword"
    ]))
    async def collect_request_data(client, message):
        user_id = message.from_user.id

        # Only handle if user is in a pending request step
        if user_id not in pending_requests:
            return  # Let user_filters handle it

        state = pending_requests[user_id]

        if state["step"] == "awaiting_title":
            # Save title, ask for year
            pending_requests[user_id] = {
                "step": "awaiting_year",
                "title": message.text.strip()
            }
            await message.reply_text(
                "📅 <b>Step 2/2 — Year</b>\n\n"
                "Send the <b>release year</b>.\n"
                "Example: <code>2011</code>\n\n"
                "Or send <code>skip</code> if unknown."
            )

        elif state["step"] == "awaiting_year":
            # Collect year
            year_text = message.text.strip()
            year = "" if year_text.lower() == "skip" else year_text
            title = state["title"]

            # Clear pending state
            del pending_requests[user_id]

            user = message.from_user
            name = user.first_name or "No Name"
            username = f"@{user.username}" if user.username else "No Username"
            now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

            # Save to DB first
            await save_request(
                user_id=user_id,
                name=name,
                username=username,
                title=title,
                year=year
            )

            # Build admin log message
            caption = (
                f"📥 <b>New Upload Request</b>\n\n"
                f"🎬 <b>Title:</b> {title}\n"
                f"📅 <b>Year:</b> {year or 'Unknown'}\n\n"
                f"👤 <b>From:</b> {name} ({username})\n"
                f"🕐 <b>Time:</b> {now}\n\n"
                f"📌 <b>Status:</b> Pending"
            )

            # Admin action buttons
            buttons = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Accept", callback_data=f"req_accept"),
                    InlineKeyboardButton("❌ Reject", callback_data=f"req_reject"),
                ],
                [
                    InlineKeyboardButton("📂 Already Available", callback_data=f"req_available"),
                ],
                [
                    InlineKeyboardButton("⏳ In Progress", callback_data=f"req_progress"),
                    InlineKeyboardButton("📤 Uploaded", callback_data=f"req_uploaded"),
                ]
            ])

            # Send to admin log channel
            sent = await client.send_message(
                chat_id=LOG_CHANNEL_ID,
                text=caption,
                reply_markup=buttons
            )

            # Save log message ID
            await set_log_message(user_id, sent.id, sent.chat.id)

            await message.reply_text(
                "✅ <b>Your request has been sent to the admin!</b>\n\n"
                "You'll be notified when it's uploaded or if it gets rejected."
            )