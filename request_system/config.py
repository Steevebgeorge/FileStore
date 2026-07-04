"""
Request System — centralized configuration.

Edit values here only. No new environment variables are required.
The bot uses LOG_CHANNEL_ID from config.py as the default request channel
so existing deployments work without changes.
"""

from config import LOG_CHANNEL_ID, ADMIN_IDS as _ENV_ADMIN_IDS

# ── Channel ──────────────────────────────────────────────────────────────────
# Admin request channel (source of truth for all requests).
# Defaults to LOG_CHANNEL_ID; override with a literal int if needed.
REQUEST_CHANNEL_ID: int = LOG_CHANNEL_ID if LOG_CHANNEL_ID else 0

# ── Admins ───────────────────────────────────────────────────────────────────
# Reuses ADMIN_IDS from the main config. Add extra IDs here if needed.
ADMIN_IDS: list[int] = list(_ENV_ADMIN_IDS)

# ── Cooldown & duplicate prevention ──────────────────────────────────────────
# Days before the same user can request the exact same title again.
USER_COOLDOWN_DAYS: int = 7

# When True, a pending request for the same title merges new users instead
# of creating a duplicate admin message.
MERGE_PENDING_DUPLICATES: bool = True

# How many recent channel messages to scan for duplicate / cooldown checks.
CHANNEL_HISTORY_SCAN_LIMIT: int = 200

# ── Pending admin note capture ───────────────────────────────────────────────
# Minutes before an unanswered "enter reason" prompt expires.
PENDING_NOTE_TIMEOUT_MINUTES: int = 30

# ── Search integration ───────────────────────────────────────────────────────
# Show a /request hint when search finds no results.
SHOW_REQUEST_HINT_ON_NO_RESULTS: bool = True
