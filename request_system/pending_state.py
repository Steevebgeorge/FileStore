"""
In-memory state for pending admin note entry.

Only temporary data lives here — the Telegram channel message is the
permanent source of truth for each request.
"""

import time
from dataclasses import dataclass
from typing import Optional

from request_system.constants import RequestStatus
from request_system.config import PENDING_NOTE_TIMEOUT_MINUTES


@dataclass
class PendingNoteState:
    """Tracks an admin who is entering an optional reason."""
    admin_id: int
    message_id: int
    chat_id: int
    status: RequestStatus
    user_ids: list[int]
    title: str
    created_at: float


# admin_id -> PendingNoteState
_pending: dict[int, PendingNoteState] = {}


def set_pending_note(state: PendingNoteState) -> None:
    _pending[state.admin_id] = state


def get_pending_note(admin_id: int) -> Optional[PendingNoteState]:
    state = _pending.get(admin_id)
    if not state:
        return None
    elapsed_min = (time.time() - state.created_at) / 60
    if elapsed_min > PENDING_NOTE_TIMEOUT_MINUTES:
        _pending.pop(admin_id, None)
        return None
    return state


def clear_pending_note(admin_id: int) -> None:
    _pending.pop(admin_id, None)


def status_prompt(status: RequestStatus) -> str:
    """Ask admin for an optional reason."""
    labels = {
        RequestStatus.AVAILABLE: "already available",
        RequestStatus.REJECTED: "rejection",
        RequestStatus.CANCELLED: "cancellation",
        RequestStatus.ON_HOLD: "on hold",
        RequestStatus.NEED_INFO: "need more info",
    }
    label = labels.get(status, "update")
    return (
        f'Enter {label} reason for "<b>{status.value}</b>" '
        f'(or send /skip to skip):'
    )
