# from pyrogram import Client, filters
# from pyrogram.types import CallbackQuery, Message, ForceReply
# from config import ADMIN_IDS
# from utils.request_db import (
#     update_request_status,
#     get_request_by_msg_id,
#     delete_request
# )

# # Temporary in-memory store for rejection reasons
# pending_rejections = {}

# def register_request_callback(app: Client):
    
#     @app.on_callback_query(filters.regex(r"^(queue|uploaded|rejected)_(.+)"))
#     async def handle_status_change(_, query: CallbackQuery):
#         if query.from_user.id not in ADMIN_IDS:
#             return await query.answer("🚫 You are not authorized!", show_alert=True)

#         action, keyword = query.data.split("_", 1)
#         message = query.message
#         message_id = message.id

#         status_map = {
#             "queue": "⏳ In Queue",
#             "uploaded": "✅ Uploaded",
#             "rejected": "❌ Rejected"
#         }
#         status = status_map.get(action)

#         # Fetch request data
#         req = await get_request_by_msg_id(message_id)
#         if not req:
#             return await query.answer("❌ Request not found.", show_alert=True)

#         name = req["name"]
#         username = req["username"]
#         user_id = req["user_id"]

#         # Prepare status update
#         new_caption = (
#             f"📥 **New Request:**\n"
#             f"🔹 **Keyword:** `{keyword}`\n"
#             f"👤 **From:** {name} ({username})\n"
#             f"📌 **Status:** {status}"
#         )

#         # Edit message in log channel
#         await message.edit_text(new_caption, reply_markup=query.message.reply_markup)
#         await update_request_status(message_id, status)

#         # Handle rejection (reason comes separately)
#         if action == "rejected":
#             pending_rejections[query.from_user.id] = {
#                 "user_id": user_id,
#                 "keyword": keyword,
#                 "message_id": message_id
#             }
#             await query.message.reply(
#                 f"❓ Please reply with a reason for rejecting `{keyword}`.",
#                 reply_markup=ForceReply(selective=True)
#             )
#             return await query.answer("Waiting for rejection reason...")

#         # Handle other status (queue / uploaded)
#         try:
#             await app.send_message(
#                 user_id,
#                 f"📢 Your request for `{keyword}` has been **{status}** by the admin."
#             )
#         except:
#             pass

#         if action == "uploaded":
#             await delete_request(message_id)

#         await query.answer(f"✅ Status changed to {status}")

#     @app.on_message(filters.private & filters.reply & filters.user(ADMIN_IDS))
#     async def receive_rejection_reason(_, message: Message):
#         admin_id = message.from_user.id
#         if admin_id not in pending_rejections:
#             return  # No pending rejection for this admin

#         # Extract saved context
#         reason_data = pending_rejections.pop(admin_id)
#         user_id = reason_data["user_id"]
#         keyword = reason_data["keyword"]
#         message_id = reason_data["message_id"]
#         reason = message.text.strip()

#         # Update request message in log channel
#         req = await get_request_by_msg_id(message_id)
#         if req:
#             name = req["name"]
#             username = req["username"]

#             updated_text = (
#                 f"📥 **New Request:**\n"
#                 f"🔹 **Keyword:** `{keyword}`\n"
#                 f"👤 **From:** {name} ({username})\n"
#                 f"📌 **Status:** ❌ Rejected\n"
#                 f"📝 **Reason:** {reason}"
#             )

#             try:
#                 await app.edit_message_text(
#                     chat_id=req["chat_id"],
#                     message_id=message_id,
#                     text=updated_text
#                 )
#             except:
#                 pass

#         # Notify user
#         try:
#             await app.send_message(
#                 user_id,
#                 f"❌ Your request for `{keyword}` was rejected.\n\n📝 **Reason:** {reason}"
#             )
#         except:
#             pass

#         await delete_request(message_id)
#         await message.reply("✅ Rejection reason sent and request deleted.")



# handlers/request_callback.py
from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from config import ADMIN_IDS
from utils.request_db import (
    get_request_by_log_msg,
    update_request_status,
    delete_request_by_log_msg
)

# In-memory: admin_id → log_message_id (for rejection reason step)
pending_rejections = {}


def register_request_callback(app: Client):

    @app.on_callback_query(filters.regex(r"^req_(accept|reject|available|progress|uploaded)$"))
    async def handle_request_action(client, query: CallbackQuery):
        # Only admins can use these
        if query.from_user.id not in ADMIN_IDS:
            return await query.answer("🚫 Not authorized.", show_alert=True)

        action = query.data.split("_", 1)[1]  # accept / reject / available / progress / uploaded
        log_msg_id = query.message.id

        # Fetch request from DB
        req = await get_request_by_log_msg(log_msg_id)
        if not req:
            return await query.answer("❌ Request not found in DB.", show_alert=True)

        user_id = req["user_id"]
        title = req["title"]
        year = req.get("year") or "Unknown"

        # ── Reject ───────────────────────────────────────────────────────────────
        if action == "reject":
            # Save context, ask admin for rejection reason
            pending_rejections[query.from_user.id] = {
                "log_msg_id": log_msg_id,
                "user_id": user_id,
                "title": title
            }
            await query.answer("Send the rejection reason in this chat.")
            await query.message.reply_text(
                f"📝 Reply with a reason for rejecting <b>{title}</b>."
            )
            return

        # ── Already Available ─────────────────────────────────────────────────────
        elif action == "available":
            await _update_log(query, "📂 Already Available in Bot")
            try:
                await client.send_message(
                    user_id,
                    f"ℹ️ <b>{title}</b> ({year}) is already available in the bot!\n\n"
                    f"Try searching with the exact title."
                )
            except Exception:
                pass
            # Delete request from DB
            await delete_request_by_log_msg(log_msg_id)
            await query.answer("Marked as already available.")

        # ── Accept ────────────────────────────────────────────────────────────────
        elif action == "accept":
            await _update_log(query, "✅ Accepted — Will be uploaded soon")
            await update_request_status(log_msg_id, "accepted")
            try:
                await client.send_message(
                    user_id,
                    f"✅ Your request for <b>{title}</b> ({year}) has been <b>accepted</b>!\n\n"
                    f"We'll notify you once it's uploaded."
                )
            except Exception:
                pass
            await query.answer("Request accepted.")

        # ── In Progress ───────────────────────────────────────────────────────────
        elif action == "progress":
            await _update_log(query, "⏳ In Progress")
            await update_request_status(log_msg_id, "in_progress")
            try:
                await client.send_message(
                    user_id,
                    f"⏳ Your request for <b>{title}</b> ({year}) is currently <b>in progress</b>!\n\n"
                    f"We'll notify you once it's uploaded."
                )
            except Exception:
                pass
            await query.answer("Marked as in progress.")

        # ── Uploaded ──────────────────────────────────────────────────────────────
        elif action == "uploaded":
            await _update_log(query, "📤 Uploaded — Completed", remove_buttons=True)
            try:
                await client.send_message(
                    user_id,
                    f"🎉 Your request for <b>{title}</b> ({year}) has been <b>uploaded</b>!\n\n"
                    f"Search for it now in the bot."
                )
            except Exception:
                pass
            # Delete request from DB — upload complete, no need to keep
            await delete_request_by_log_msg(log_msg_id)
            await query.answer("Marked as uploaded. Request deleted from DB.")

    # ── Admin sends rejection reason ──────────────────────────────────────────────
    @app.on_message(filters.private & filters.text & filters.user(ADMIN_IDS))
    async def receive_rejection_reason(client, message):
        admin_id = message.from_user.id

        if admin_id not in pending_rejections:
            return  # Not in a rejection flow

        data = pending_rejections.pop(admin_id)
        log_msg_id = data["log_msg_id"]
        user_id = data["user_id"]
        title = data["title"]
        reason = message.text.strip()

        # Update log channel message
        req = await get_request_by_log_msg(log_msg_id)
        if req:
            try:
                await client.edit_message_text(
                    chat_id=req["log_chat_id"],
                    message_id=log_msg_id,
                    text=(
                        f"📥 <b>Upload Request</b>\n\n"
                        f"🎬 <b>Title:</b> {title}\n"
                        f"📅 <b>Year:</b> {req.get('year') or 'Unknown'}\n\n"
                        f"👤 <b>From:</b> {req['name']} ({req['username']})\n\n"
                        f"📌 <b>Status:</b> ❌ Rejected\n"
                        f"📝 <b>Reason:</b> {reason}"
                    )
                )
            except Exception:
                pass

        # Notify user
        try:
            await client.send_message(
                user_id,
                f"❌ Your request for <b>{title}</b> was <b>rejected</b>.\n\n"
                f"📝 <b>Reason:</b> {reason}"
            )
        except Exception:
            pass

        # Delete from DB
        await delete_request_by_log_msg(log_msg_id)
        await message.reply_text("✅ Rejection sent and request deleted from DB.")


# ── Helper: update the log channel message status text ───────────────────────
async def _update_log(query: CallbackQuery, status_text: str, remove_buttons: bool = False):
    """Edit the log channel message to reflect new status."""
    original = query.message.text or ""

    # Replace the status line
    import re
    new_text = re.sub(r"📌 <b>Status:</b> .+", f"📌 <b>Status:</b> {status_text}", original)
    if "📌 <b>Status:</b>" not in original:
        new_text = original + f"\n\n📌 <b>Status:</b> {status_text}"

    try:
        await query.message.edit_text(
            new_text,
            reply_markup=None if remove_buttons else query.message.reply_markup
        )
    except Exception:
        pass