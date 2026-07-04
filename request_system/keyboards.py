"""Inline keyboard builders for admin request actions."""

from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from request_system.constants import (
    RequestStatus,
    STATUS_CALLBACK_CODES,
    CALLBACK_PREFIX,
)


def build_status_keyboard(message_id: int) -> InlineKeyboardMarkup:
    """
    Build the admin action keyboard for a request message.
    callback_data format: reqst:{code}:{message_id}  (fits in 64 bytes)
    """
    def btn(label: str, status: RequestStatus) -> InlineKeyboardButton:
        code = STATUS_CALLBACK_CODES[status]
        return InlineKeyboardButton(
            label,
            callback_data=f"{CALLBACK_PREFIX}:{code}:{message_id}",
        )

    return InlineKeyboardMarkup([
        [
            btn("🟡 Queue", RequestStatus.QUEUE),
            btn("⬆ Uploading", RequestStatus.UPLOADING),
            btn("✅ Uploaded", RequestStatus.UPLOADED),
        ],
        [
            btn("🔍 Already Available", RequestStatus.AVAILABLE),
            btn("❌ Rejected", RequestStatus.REJECTED),
        ],
        [
            btn("🚫 Cancelled", RequestStatus.CANCELLED),
            btn("⏸ On Hold", RequestStatus.ON_HOLD),
            btn("ℹ Need More Info", RequestStatus.NEED_INFO),
        ],
    ])
