"""Entry point — register the request system with the bot."""

from pyrogram import Client

from request_system.user_handler import register_user_handler
from request_system.admin_handler import register_admin_handler


def register_request_system(app: Client) -> None:
    """
    Plug-in registration for the user request system.
    Called from bot.py instead of the legacy request handlers.
    """
    register_user_handler(app)
    register_admin_handler(app)
