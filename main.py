# Set a default event loop BEFORE any pyrogram/pyromod imports.
# pyrogram's sync.py calls asyncio.get_event_loop() at import time,
# which raises RuntimeError on Python 3.10+ if no loop exists yet.
import asyncio
try:
    loop = asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

from bot import Bot
import pyrogram.utils

pyrogram.utils.MIN_CHANNEL_ID = -1009147483647

if __name__ == "__main__":
    Bot().run()
