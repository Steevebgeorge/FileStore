"""Status definitions and emoji mappings for the request system."""

from enum import Enum


class RequestStatus(str, Enum):
    PENDING = "pending"
    QUEUE = "queue"
    UPLOADING = "uploading"
    UPLOADED = "uploaded"
    AVAILABLE = "available"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    ON_HOLD = "on_hold"
    NEED_INFO = "need_info"


# Display labels shown in admin channel messages
STATUS_LABELS: dict[RequestStatus, str] = {
    RequestStatus.PENDING: "🟡 Pending",
    RequestStatus.QUEUE: "🟡 Queue",
    RequestStatus.UPLOADING: "⬆ Uploading",
    RequestStatus.UPLOADED: "✅ Uploaded",
    RequestStatus.AVAILABLE: "🔍 Already Available",
    RequestStatus.REJECTED: "❌ Rejected",
    RequestStatus.CANCELLED: "🚫 Cancelled",
    RequestStatus.ON_HOLD: "⏸ On Hold",
    RequestStatus.NEED_INFO: "ℹ Need More Info",
}

# Short codes used in callback_data (must stay under 64 bytes total)
STATUS_CALLBACK_CODES: dict[RequestStatus, str] = {
    RequestStatus.QUEUE: "q",
    RequestStatus.UPLOADING: "u",
    RequestStatus.UPLOADED: "p",
    RequestStatus.AVAILABLE: "a",
    RequestStatus.REJECTED: "r",
    RequestStatus.CANCELLED: "c",
    RequestStatus.ON_HOLD: "h",
    RequestStatus.NEED_INFO: "i",
}

CALLBACK_TO_STATUS: dict[str, RequestStatus] = {
    v: k for k, v in STATUS_CALLBACK_CODES.items()
}

# Statuses where admin may optionally provide a reason
STATUSES_WITH_OPTIONAL_REASON: frozenset[RequestStatus] = frozenset({
    RequestStatus.AVAILABLE,
    RequestStatus.REJECTED,
    RequestStatus.CANCELLED,
    RequestStatus.ON_HOLD,
    RequestStatus.NEED_INFO,
})

# Active (non-final) statuses used for duplicate merging
ACTIVE_STATUSES: frozenset[RequestStatus] = frozenset({
    RequestStatus.PENDING,
    RequestStatus.QUEUE,
    RequestStatus.UPLOADING,
    RequestStatus.ON_HOLD,
    RequestStatus.NEED_INFO,
})

# Callback prefix — format: reqst:{code}:{message_id}
CALLBACK_PREFIX = "reqst"
