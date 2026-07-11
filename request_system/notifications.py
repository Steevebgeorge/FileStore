"""User notification messages for request status changes."""

from request_system.constants import RequestStatus


def get_user_notification(status: RequestStatus, title: str, reason: str | None = None) -> str:
    """Return a friendly notification message for the requesting user."""
    messages = {
        RequestStatus.QUEUE: (
            f'✅ Your request for "<b>{title}</b>" has been added to the upload queue.'
        ),
        RequestStatus.UPLOADING: (
            f'⬆ Your requested content "<b>{title}</b>" is currently being uploaded.'
        ),
        RequestStatus.UPLOADED: (
            f'🎉 Good news! Your requested content "<b>{title}</b>" has now been uploaded.\n\n'
            f'Please search again to find it.'
        ),
        RequestStatus.AVAILABLE: (
            f'🔍 The requested content "<b>{title}</b>" is already available in the bot.\n\n'
            f'Please search again.'
        ),
        RequestStatus.REJECTED: (
            f'❌ Your request for "<b>{title}</b>" has been rejected.'
        ),
        RequestStatus.CANCELLED: (
            f'🚫 Your request for "<b>{title}</b>" has been cancelled.'
        ),
        RequestStatus.ON_HOLD: (
            f'⏸ Your request for "<b>{title}</b>" is on hold.'
        ),
        RequestStatus.NEED_INFO: (
            f'ℹ We need more information about your request for "<b>{title}</b>".'
        ),
    }

    text = messages.get(status, f'📢 Your request for "<b>{title}</b>" was updated.')
    if reason and status in {
        RequestStatus.AVAILABLE,
        RequestStatus.REJECTED,
        RequestStatus.CANCELLED,
        RequestStatus.ON_HOLD,
        RequestStatus.NEED_INFO,
    }:
        text += f"\n\n<b>Reason:</b>\n{reason}"
    return text


def get_merge_acknowledgement(title: str, request_count: int) -> str:
    """Message when a user's request is merged into an existing pending request."""
    return (
        f'📌 Your request for "<b>{title}</b>" has been noted.\n\n'
        f'This title is already in our queue — requested by <b>{request_count}</b> users.'
    )


def get_request_received_ack(title: str) -> str:
    """Confirmation after a new request is submitted."""
    return (
        f'✅ Your request for "<b>{title}</b>" has been sent to the admin.\n\n'
        f'We will notify you when the status changes.'
    )


def get_cooldown_message() -> str:
    return "You have already requested this content recently. Please try again later."


def get_prompt_for_title() -> str:
    return "Please send the series name you would like to request."


# Shown when search finds no results (optional integration)
NO_RESULTS_HINT = (
    "No results found.\n\n"
    "Use /request or #request to request this content."
)
