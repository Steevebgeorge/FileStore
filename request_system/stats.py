"""
Future admin statistics — scan the request channel for aggregated counts.

No commands are wired yet; import these helpers when building /requeststats etc.
All data comes from Telegram channel messages (no database).
"""

from collections import Counter
from dataclasses import dataclass, field

from pyrogram import Client

from request_system.config import REQUEST_CHANNEL_ID, CHANNEL_HISTORY_SCAN_LIMIT
from request_system.constants import RequestStatus
from request_system.formatting import parse_request_message


@dataclass
class RequestStats:
    """Aggregated request statistics from channel history."""
    pending: int = 0
    queue: int = 0
    uploading: int = 0
    uploaded: int = 0
    available: int = 0
    rejected: int = 0
    cancelled: int = 0
    on_hold: int = 0
    need_info: int = 0
    most_requested: list[tuple[str, int]] = field(default_factory=list)


_STATUS_FIELD = {
    RequestStatus.PENDING: "pending",
    RequestStatus.QUEUE: "queue",
    RequestStatus.UPLOADING: "uploading",
    RequestStatus.UPLOADED: "uploaded",
    RequestStatus.AVAILABLE: "available",
    RequestStatus.REJECTED: "rejected",
    RequestStatus.CANCELLED: "cancelled",
    RequestStatus.ON_HOLD: "on_hold",
    RequestStatus.NEED_INFO: "need_info",
}


async def collect_stats(app: Client, limit: int = CHANNEL_HISTORY_SCAN_LIMIT) -> RequestStats:
    """Scan the request channel and return aggregated statistics."""
    stats = RequestStats()
    title_counts: Counter[str] = Counter()

    if not REQUEST_CHANNEL_ID:
        return stats

    try:
        async for msg in app.get_chat_history(REQUEST_CHANNEL_ID, limit=limit):
            if not msg.text:
                continue
            req = parse_request_message(msg.text, msg.id, msg.chat.id)
            if not req:
                continue

            field_name = _STATUS_FIELD.get(req.status)
            if field_name:
                setattr(stats, field_name, getattr(stats, field_name) + 1)

            title_counts[req.title] += req.request_count
    except Exception:
        pass

    stats.most_requested = title_counts.most_common(10)
    return stats
