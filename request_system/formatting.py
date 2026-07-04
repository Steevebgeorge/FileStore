"""
Build and parse admin-channel request messages.

The Telegram message is the source of truth. A compact metadata block at the
bottom (inside a <code> tag) stores machine-readable fields; visible text is
human-friendly for admins.
"""

import base64
import re
from datetime import datetime, timezone
from typing import Optional

from request_system.constants import RequestStatus, STATUS_LABELS

# ── Metadata block delimiters ────────────────────────────────────────────────
_META_START = "RS_META|"
_META_END = "|RS_END"


def normalize_title(title: str) -> str:
    """Normalize a title for duplicate comparison."""
    return " ".join(title.lower().split())


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """Human-readable timestamp for admin messages."""
    dt = dt or datetime.now(timezone.utc)
    return dt.strftime("%d %B %Y\n%I:%M %p")


def _encode_meta(fields: dict[str, str]) -> str:
    """Serialize metadata as a single-line key=value string."""
    pairs = [f"{k}={v}" for k, v in fields.items()]
    raw = _META_START + "|".join(pairs) + _META_END
    return raw


def _decode_meta(text: str) -> dict[str, str]:
    """Extract metadata key=value pairs from message text."""
    match = re.search(re.escape(_META_START) + r"(.*?)" + re.escape(_META_END), text)
    if not match:
        return {}
    result = {}
    for part in match.group(1).split("|"):
        if "=" in part:
            key, _, value = part.partition("=")
            result[key.strip()] = value.strip()
    return result


def _parse_user_ids(meta: dict[str, str]) -> list[int]:
    raw = meta.get("user_ids", "")
    ids = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
    return ids


def _b64_encode(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii")


def _b64_decode(text: str) -> str:
    try:
        return base64.urlsafe_b64decode(text.encode("ascii")).decode("utf-8")
    except Exception:
        return text


class RequestData:
    """Parsed representation of a request stored in a channel message."""

    __slots__ = (
        "message_id", "chat_id", "user_ids", "usernames", "first_names",
        "title", "status", "requested_at", "updated_at", "updated_by",
        "admin_reason", "request_count",
    )

    def __init__(
        self,
        message_id: int,
        chat_id: int,
        user_ids: list[int],
        usernames: list[str],
        first_names: list[str],
        title: str,
        status: RequestStatus,
        requested_at: datetime,
        updated_at: Optional[datetime] = None,
        updated_by: Optional[str] = None,
        admin_reason: Optional[str] = None,
        request_count: int = 1,
    ):
        self.message_id = message_id
        self.chat_id = chat_id
        self.user_ids = user_ids
        self.usernames = usernames
        self.first_names = first_names
        self.title = title
        self.status = status
        self.requested_at = requested_at
        self.updated_at = updated_at
        self.updated_by = updated_by
        self.admin_reason = admin_reason
        self.request_count = request_count

    @property
    def primary_user_id(self) -> int:
        return self.user_ids[0] if self.user_ids else 0

    @property
    def normalized_title(self) -> str:
        return normalize_title(self.title)


def build_request_message(
    message_id: int,
    user_ids: list[int],
    usernames: list[str],
    first_names: list[str],
    title: str,
    status: RequestStatus = RequestStatus.PENDING,
    requested_at: Optional[datetime] = None,
    updated_at: Optional[datetime] = None,
    updated_by: Optional[str] = None,
    admin_reason: Optional[str] = None,
) -> str:
    """Build the full admin-channel message text."""
    requested_at = requested_at or datetime.now(timezone.utc)
    request_count = len(user_ids)

    # Primary requester shown in the header
    primary_name = first_names[0] if first_names else "Unknown"
    primary_username = usernames[0] if usernames else "No Username"
    username_display = f"@{primary_username.lstrip('@')}" if primary_username != "No Username" else primary_username

    lines = [
        "<b>New Content Request</b>",
        "",
        f"<b>Request ID:</b> #{message_id}",
        "",
        "<b>Requested By:</b>",
        f"{primary_name} ({username_display})",
        "",
        "<b>User ID:</b>",
        str(user_ids[0]),
        "",
        "<b>Requested Content:</b>",
        title,
        "",
        f"<b>Requested At:</b>",
        format_timestamp(requested_at),
        "",
        f"<b>Current Status:</b>",
        STATUS_LABELS[status],
    ]

    if request_count > 1:
        lines.extend([
            "",
            f"<b>Requested by:</b> {request_count} users",
        ])

    if updated_at and updated_by:
        lines.extend([
            "",
            f"<b>Updated By:</b>",
            updated_by,
            "",
            f"<b>Updated At:</b>",
            format_timestamp(updated_at),
        ])

    if admin_reason:
        lines.extend([
            "",
            "<b>Reason:</b>",
            admin_reason,
        ])

    # Machine-readable metadata block (hidden in monospace, easy to parse)
    meta = _encode_meta({
        "title": _b64_encode(title),
        "user_ids": ",".join(str(uid) for uid in user_ids),
        "usernames": _b64_encode(",".join(usernames)),
        "first_names": _b64_encode(",".join(first_names)),
        "status": status.value,
        "requested_at": requested_at.isoformat(),
        "updated_at": updated_at.isoformat() if updated_at else "",
        "updated_by": _b64_encode(updated_by or ""),
        "reason": _b64_encode(admin_reason or ""),
        "count": str(request_count),
    })
    lines.extend(["", f"<code>{meta}</code>"])

    return "\n".join(lines)


def parse_request_message(text: str, message_id: int, chat_id: int) -> Optional[RequestData]:
    """Parse a channel message back into RequestData. Returns None if invalid."""
    if not text or _META_START not in text:
        return None

    meta = _decode_meta(text)
    if not meta.get("title"):
        return None

    title = _b64_decode(meta["title"])
    user_ids = _parse_user_ids(meta)
    if not user_ids:
        return None

    usernames = _b64_decode(meta.get("usernames", "")).split(",") if meta.get("usernames") else ["No Username"]
    first_names = _b64_decode(meta.get("first_names", "")).split(",") if meta.get("first_names") else ["Unknown"]

    try:
        status = RequestStatus(meta.get("status", RequestStatus.PENDING.value))
    except ValueError:
        status = RequestStatus.PENDING

    try:
        requested_at = datetime.fromisoformat(meta["requested_at"])
    except (KeyError, ValueError):
        requested_at = datetime.now(timezone.utc)

    updated_at = None
    if meta.get("updated_at"):
        try:
            updated_at = datetime.fromisoformat(meta["updated_at"])
        except ValueError:
            pass

    updated_by = _b64_decode(meta.get("updated_by", "")) or None
    admin_reason = _b64_decode(meta.get("reason", "")) or None
    request_count = int(meta.get("count", len(user_ids)))

    return RequestData(
        message_id=message_id,
        chat_id=chat_id,
        user_ids=user_ids,
        usernames=usernames,
        first_names=first_names,
        title=title,
        status=status,
        requested_at=requested_at,
        updated_at=updated_at,
        updated_by=updated_by,
        admin_reason=admin_reason,
        request_count=request_count,
    )


def merge_user_into_request(existing: RequestData, user_id: int, username: str, first_name: str) -> RequestData:
    """Return a copy of RequestData with an additional requester appended."""
    user_ids = list(existing.user_ids)
    usernames = list(existing.usernames)
    first_names = list(existing.first_names)

    if user_id not in user_ids:
        user_ids.append(user_id)
        usernames.append(username)
        first_names.append(first_name)

    return RequestData(
        message_id=existing.message_id,
        chat_id=existing.chat_id,
        user_ids=user_ids,
        usernames=usernames,
        first_names=first_names,
        title=existing.title,
        status=existing.status,
        requested_at=existing.requested_at,
        updated_at=existing.updated_at,
        updated_by=existing.updated_by,
        admin_reason=existing.admin_reason,
        request_count=len(user_ids),
    )
