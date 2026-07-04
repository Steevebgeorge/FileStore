"""
Duplicate detection and cooldown checks by scanning the request channel.

No database is used — recent channel messages are the index for active requests.
An in-memory cache avoids repeated full scans within a short window.
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from pyrogram import Client

from request_system.config import (
    REQUEST_CHANNEL_ID,
    USER_COOLDOWN_DAYS,
    MERGE_PENDING_DUPLICATES,
    CHANNEL_HISTORY_SCAN_LIMIT,
)
from request_system.constants import ACTIVE_STATUSES
from request_system.formatting import (
    RequestData,
    normalize_title,
    parse_request_message,
)

# Simple TTL cache: (user_id, normalized_title) -> last request datetime
_user_title_cache: dict[tuple[int, str], datetime] = {}

# normalized_title -> RequestData for active pending requests
_active_title_cache: dict[str, RequestData] = {}

_cache_built_at: float = 0
_CACHE_TTL_SECONDS = 60


async def _scan_channel(app: Client) -> list[RequestData]:
    """Fetch and parse recent request messages from the admin channel."""
    if not REQUEST_CHANNEL_ID:
        return []

    requests: list[RequestData] = []
    try:
        async for msg in app.get_chat_history(
            REQUEST_CHANNEL_ID,
            limit=CHANNEL_HISTORY_SCAN_LIMIT,
        ):
            if not msg.text:
                continue
            parsed = parse_request_message(msg.text, msg.id, msg.chat.id)
            if parsed:
                requests.append(parsed)
    except Exception:
        pass
    return requests


async def _ensure_cache(app: Client) -> None:
    """Refresh in-memory caches if stale."""
    global _cache_built_at
    if time.time() - _cache_built_at < _CACHE_TTL_SECONDS:
        return

    _user_title_cache.clear()
    _active_title_cache.clear()

    for req in await _scan_channel(app):
        norm = req.normalized_title
        for uid in req.user_ids:
            key = (uid, norm)
            existing = _user_title_cache.get(key)
            if not existing or req.requested_at > existing:
                _user_title_cache[key] = req.requested_at

        if req.status in ACTIVE_STATUSES:
            existing = _active_title_cache.get(norm)
            if not existing or req.message_id > existing.message_id:
                _active_title_cache[norm] = req

    _cache_built_at = time.time()


def invalidate_cache() -> None:
    """Force cache refresh on next check (call after creating/updating requests)."""
    global _cache_built_at
    _cache_built_at = 0


async def check_user_cooldown(app: Client, user_id: int, title: str) -> bool:
    """
    Return True if the user IS allowed to request (not on cooldown).
    Return False if they recently requested the same title.
    """
    await _ensure_cache(app)
    norm = normalize_title(title)
    key = (user_id, norm)
    last = _user_title_cache.get(key)
    if not last:
        return True
    cutoff = datetime.now(timezone.utc) - timedelta(days=USER_COOLDOWN_DAYS)
    return last < cutoff


async def find_active_duplicate(app: Client, title: str) -> Optional[RequestData]:
    """
    Find an existing active (pending/queued/etc.) request for the same title.
    Returns None if no duplicate or merging is disabled.
    """
    if not MERGE_PENDING_DUPLICATES:
        return None
    await _ensure_cache(app)
    return _active_title_cache.get(normalize_title(title))


def register_new_request(user_id: int, title: str, req: RequestData) -> None:
    """Update caches immediately after creating or editing a request."""
    invalidate_cache()
    norm = normalize_title(title)
    _user_title_cache[(user_id, norm)] = req.requested_at
    if req.status in ACTIVE_STATUSES:
        _active_title_cache[norm] = req
