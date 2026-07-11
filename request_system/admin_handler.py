"""
Admin callback handlers for request status updates and optional notes.
"""

import logging
import time
from datetime import datetime, timezone

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, Message, ForceReply

from request_system.config import ADMIN_IDS, REQUEST_CHANNEL_ID
from request_system.constants import (
    RequestStatus,
    STATUSES_WITH_OPTIONAL_REASON,
    CALLBACK_PREFIX,
    CALLBACK_TO_STATUS,
)
from request_system.formatting import build_request_message, parse_request_message
from request_system.keyboards import build_status_keyboard
from request_system import notifications
from request_system import cooldown
from request_system.pending_state import (
    PendingNoteState,
    set_pending_note,
    get_pending_note,
    clear_pending_note,
)

logger = logging.getLogger(__name__)

_REASON_PROMPTS = {
    RequestStatus.AVAILABLE: 'Enter reason/details for already available "<b>{title}</b>" (or send /skip):',
    RequestStatus.REJECTED: 'Enter rejection reason for "<b>{title}</b>" (or send /skip):',
    RequestStatus.CANCELLED: 'Enter cancellation reason for "<b>{title}</b>" (or send /skip):',
    RequestStatus.ON_HOLD: 'Enter on hold reason for "<b>{title}</b>" (or send /skip):',
    RequestStatus.NEED_INFO: 'Enter details needed for "<b>{title}</b>" (or send /skip):',
}


def _admin_display_name(user) -> str:
    if user.first_name:
        return user.first_name
    if user.username:
        return f"@{user.username}"
    return str(user.id)


async def _notify_users(app: Client, user_ids: list[int], text: str) -> None:
    """Notify all requesting users, ignoring blocked-bot errors."""
    for uid in user_ids:
        try:
            await app.send_message(uid, text)
        except Exception:
            pass


async def _apply_status_update(
    app: Client,
    query: CallbackQuery,
    req_message_id: int,
    new_status: RequestStatus,
    admin_name: str,
    reason: str | None = None,
) -> bool:
    """Edit the admin channel message and notify users. Returns False on failure."""
    message = query.message
    text = message.text or message.caption or ""
    req = parse_request_message(text, req_message_id, message.chat.id)

    if not req:
        return False

    now = datetime.now(timezone.utc)
    updated_text = build_request_message(
        message_id=req.message_id,
        user_ids=req.user_ids,
        usernames=req.usernames,
        first_names=req.first_names,
        title=req.title,
        status=new_status,
        requested_at=req.requested_at,
        updated_at=now,
        updated_by=admin_name,
        admin_reason=reason,
    )

    try:
        await message.edit_text(
            updated_text,
            reply_markup=build_status_keyboard(req.message_id),
        )
    except Exception as e:
        logger.warning("Failed to edit request message %s: %s", req_message_id, e)
        try:
            await app.edit_message_text(
                chat_id=message.chat.id,
                message_id=req_message_id,
                text=updated_text,
                reply_markup=build_status_keyboard(req.message_id),
            )
        except Exception:
            return False

    cooldown.invalidate_cache()

    notify_text = notifications.get_user_notification(new_status, req.title, reason)
    await _notify_users(app, req.user_ids, notify_text)
    return True


def register_admin_handler(app: Client) -> None:
    """Register admin callback and reason-reply handlers."""

    @app.on_callback_query(filters.regex(rf"^{CALLBACK_PREFIX}:[a-z]:(\d+)$"))
    async def handle_status_callback(client: Client, query: CallbackQuery):
        if query.from_user.id not in ADMIN_IDS:
            return await query.answer("🚫 You are not authorized!", show_alert=True)

        parts = query.data.split(":")
        if len(parts) != 3:
            return await query.answer("❌ Invalid action.", show_alert=True)

        _, code, msg_id_str = parts
        try:
            req_message_id = int(msg_id_str)
        except ValueError:
            return await query.answer("❌ Invalid request.", show_alert=True)

        new_status = CALLBACK_TO_STATUS.get(code)
        if not new_status:
            return await query.answer("❌ Unknown status.", show_alert=True)

        text = query.message.text or query.message.caption or ""
        req = parse_request_message(text, req_message_id, query.message.chat.id)
        if not req:
            return await query.answer("❌ Request data not found in message.", show_alert=True)

        if req.status == new_status:
            return await query.answer("ℹ️ Status is already set.", show_alert=False)

        admin_name = _admin_display_name(query.from_user)

        if new_status in STATUSES_WITH_OPTIONAL_REASON:
            set_pending_note(PendingNoteState(
                admin_id=query.from_user.id,
                message_id=req_message_id,
                chat_id=query.message.chat.id,
                status=new_status,
                user_ids=list(req.user_ids),
                title=req.title,
                created_at=time.time(),
            ))
            logger.info("Admin %s selected status %s. Prompting for reason in private chat.", query.from_user.id, new_status)
            try:
                await client.send_message(
                    chat_id=query.from_user.id,
                    text=_REASON_PROMPTS[new_status].format(title=req.title),
                    reply_markup=ForceReply(selective=True),
                )
                await query.answer("📬 Check your private chat with the bot to enter the reason!", show_alert=False)
            except Exception as e:
                logger.warning("Failed to send reason prompt in private to admin %s: %s", query.from_user.id, e)
                clear_pending_note(query.from_user.id)
                await query.answer("⚠️ Please start/unblock the bot in private chat first to enter the reason!", show_alert=True)
            return

        ok = await _apply_status_update(
            client, query, req_message_id, new_status, admin_name
        )
        if ok:
            await query.answer(f"✅ Status updated")
        else:
            await query.answer("❌ Failed to update request.", show_alert=True)

    @app.on_message(filters.private & filters.reply & filters.user(ADMIN_IDS))
    async def handle_admin_reason_reply(client: Client, message: Message):
        """Capture optional reason after admin clicks Rejected / Cancelled / etc."""
        admin_id = message.from_user.id
        logger.info("Received reply message in private chat from user: %s", admin_id)
        pending = get_pending_note(admin_id)
        if not pending:
            logger.info("No pending reason-state found for user: %s", admin_id)
            return

        reason = None if (message.text or "").strip().lower() == "/skip" else (message.text or "").strip()
        clear_pending_note(admin_id)

        admin_name = _admin_display_name(message.from_user)

        try:
            channel_msg = await client.get_messages(pending.chat_id, pending.message_id)
        except Exception:
            await message.reply("❌ Could not find the original request message.")
            return

        text = channel_msg.text or channel_msg.caption or ""
        req = parse_request_message(text, pending.message_id, pending.chat_id)
        if not req:
            await message.reply("❌ Request data could not be parsed.")
            return

        now = datetime.now(timezone.utc)
        updated_text = build_request_message(
            message_id=req.message_id,
            user_ids=req.user_ids,
            usernames=req.usernames,
            first_names=req.first_names,
            title=req.title,
            status=pending.status,
            requested_at=req.requested_at,
            updated_at=now,
            updated_by=admin_name,
            admin_reason=reason,
        )

        try:
            await client.edit_message_text(
                chat_id=pending.chat_id,
                message_id=pending.message_id,
                text=updated_text,
                reply_markup=build_status_keyboard(req.message_id),
            )
        except Exception as e:
            logger.warning("Failed to edit request after reason: %s", e)
            await message.reply("❌ Failed to update the request message.")
            return

        cooldown.invalidate_cache()
        notify_text = notifications.get_user_notification(
            pending.status, req.title, reason
        )
        await _notify_users(client, req.user_ids, notify_text)
        await message.reply("✅ Status updated and user notified.")
