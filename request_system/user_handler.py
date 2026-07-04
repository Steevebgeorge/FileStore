"""
User-facing handlers for /request and #request commands.
"""

import logging

from pyrogram import Client, filters
from pyrogram.types import Message

from request_system.config import REQUEST_CHANNEL_ID
from request_system.formatting import (
    build_request_message,
    merge_user_into_request,
    parse_request_message,
)
from request_system.keyboards import build_status_keyboard
from request_system.constants import RequestStatus
from request_system import cooldown
from request_system import notifications

logger = logging.getLogger(__name__)

# Tracks users waiting for a title after bare /request
_awaiting_title: set[int] = set()


def is_awaiting_title(user_id: int) -> bool:
    return user_id in _awaiting_title


def _extract_title_from_command(text: str) -> str | None:
    """
    Extract title from /request Title or #request Title.
    Returns None if only the command was sent without a title.
    """
    text = text.strip()
    if text.startswith("/request"):
        parts = text.split(None, 1)
        return parts[1].strip() if len(parts) > 1 else None
    if text.lower().startswith("#request"):
        parts = text.split(None, 1)
        return parts[1].strip() if len(parts) > 1 else None
    return None


def _is_bare_request_command(text: str) -> bool:
    text = text.strip()
    return text.lower() in ("/request", "#request")


async def submit_request(app: Client, message: Message, title: str) -> None:
    """Create or merge a content request and post it to the admin channel."""
    if not REQUEST_CHANNEL_ID:
        return await message.reply_text(
            "⚠️ Request system is not configured. Please contact the admin."
        )

    if not title or len(title) < 2:
        return await message.reply_text("❌ Please provide a valid movie or series name.")

    user = message.from_user
    user_id = user.id
    first_name = user.first_name or "Unknown"
    username = user.username or "No Username"

    if not await cooldown.check_user_cooldown(app, user_id, title):
        return await message.reply_text(notifications.get_cooldown_message())

    existing = await cooldown.find_active_duplicate(app, title)
    if existing:
        if user_id in existing.user_ids:
            return await message.reply_text(notifications.get_cooldown_message())

        merged = merge_user_into_request(existing, user_id, username, first_name)
        text = build_request_message(
            message_id=merged.message_id,
            user_ids=merged.user_ids,
            usernames=merged.usernames,
            first_names=merged.first_names,
            title=merged.title,
            status=merged.status,
            requested_at=merged.requested_at,
            updated_at=merged.updated_at,
            updated_by=merged.updated_by,
            admin_reason=merged.admin_reason,
        )
        try:
            await app.edit_message_text(
                chat_id=merged.chat_id,
                message_id=merged.message_id,
                text=text,
                reply_markup=build_status_keyboard(merged.message_id),
            )
        except Exception as e:
            logger.warning("Failed to edit merged request message: %s", e)

        cooldown.register_new_request(user_id, title, merged)
        return await message.reply_text(
            notifications.get_merge_acknowledgement(title, merged.request_count)
        )

    placeholder = build_request_message(
        message_id=0,
        user_ids=[user_id],
        usernames=[username],
        first_names=[first_name],
        title=title,
        status=RequestStatus.PENDING,
    )

    try:
        sent = await app.send_message(
            chat_id=REQUEST_CHANNEL_ID,
            text=placeholder,
            reply_markup=build_status_keyboard(0),
        )
    except Exception as e:
        logger.error("Failed to post request to admin channel: %s", e)
        return await message.reply_text(
            "⚠️ Could not send your request. Please try again later."
        )

    final_text = build_request_message(
        message_id=sent.id,
        user_ids=[user_id],
        usernames=[username],
        first_names=[first_name],
        title=title,
        status=RequestStatus.PENDING,
    )

    try:
        await app.edit_message_text(
            chat_id=sent.chat.id,
            message_id=sent.id,
            text=final_text,
            reply_markup=build_status_keyboard(sent.id),
        )
    except Exception as e:
        logger.warning("Failed to update request ID in message: %s", e)

    req = parse_request_message(final_text, sent.id, sent.chat.id)
    if req:
        cooldown.register_new_request(user_id, title, req)

    await message.reply_text(notifications.get_request_received_ack(title))


async def try_handle_pending_title(app: Client, message: Message) -> bool:
    """
    If user previously sent bare /request, treat this message as the title.
    Returns True if handled (caller should skip search).
    """
    user_id = message.from_user.id
    if user_id not in _awaiting_title:
        return False

    text = (message.text or "").strip()
    if text.startswith("/") or text.startswith("#"):
        _awaiting_title.discard(user_id)
        return False

    _awaiting_title.discard(user_id)
    await submit_request(app, message, text)
    return True


def register_user_handler(app: Client) -> None:
    """Register /request and #request command handlers."""

    @app.on_message(
        filters.private
        & (
            filters.command("request")
            | filters.regex(r"(?i)^#request(\s|$)")
        )
    )
    async def handle_request_command(client: Client, message: Message):
        text = message.text or ""
        title = _extract_title_from_command(text)

        if title:
            return await submit_request(client, message, title)

        if _is_bare_request_command(text):
            _awaiting_title.add(message.from_user.id)
            return await message.reply_text(notifications.get_prompt_for_title())
