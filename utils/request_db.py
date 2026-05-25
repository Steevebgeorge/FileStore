# from motor.motor_asyncio import AsyncIOMotorClient
# from config import DB_URI
# from datetime import datetime, timedelta

# # Mongo client setup
# client = AsyncIOMotorClient(DB_URI)
# db = client["filterbot"]
# requests_col = db["requests"]

# # Save a new request
# async def save_request(keyword, user_id, name, username, message_id, chat_id):
#     await requests_col.insert_one({
#         "keyword": keyword,
#         "user_id": user_id,
#         "name": name,
#         "username": username,
#         "message_id": message_id,
#         "chat_id": chat_id,
#         "status": "Pending",
#         "timestamp": datetime.utcnow()  # Required for cooldown logic
#     })

# # Update request status (Queue, Uploaded, Rejected)
# async def update_request_status(message_id, new_status):
#     await requests_col.update_one(
#         {"message_id": message_id},
#         {"$set": {"status": new_status}}
#     )


#     # Get latest request by user ID
# async def get_request_by_user_id(user_id):
#     return await requests_col.find_one({"user_id": user_id})


# # Get request by message ID (used in callback handling)
# async def get_request_by_msg_id(message_id):
#     return await requests_col.find_one({"message_id": message_id})

# # Delete a request by message ID
# async def delete_request(message_id):
#     await requests_col.delete_one({"message_id": message_id})

# # Cooldown check: Can user send a new request?
# async def can_request(user_id):
#     doc = await requests_col.find_one({"user_id": user_id})
#     if not doc:
#         return True
#     last_time = doc.get("timestamp")
#     if not last_time:
#         return True
#     return datetime.utcnow() - last_time > timedelta(hours=24)

# # Set/update user's last request timestamp
# async def set_request_timestamp(user_id):
#     await requests_col.update_one(
#         {"user_id": user_id},
#         {"$set": {"timestamp": datetime.utcnow()}},
#         upsert=True
#     )


# utils/request_db.py
from motor.motor_asyncio import AsyncIOMotorClient
from config import DB_URI
from datetime import datetime, timedelta

client = AsyncIOMotorClient(DB_URI)
db = client["filterbot"]
requests_col = db["upload_requests"]  # separate collection, won't touch filters


async def save_request(user_id, name, username, title, year):
    """Save a new upload request."""
    await requests_col.insert_one({
        "user_id": user_id,
        "name": name,
        "username": username,
        "title": title,
        "year": year,
        "status": "pending",
        "log_message_id": None,   # message ID in admin log channel
        "log_chat_id": None,
        "created_at": datetime.utcnow()
    })


async def get_request_by_log_msg(message_id: int):
    """Get request by the admin log channel message ID."""
    return await requests_col.find_one({"log_message_id": message_id})


async def set_log_message(user_id, log_message_id, log_chat_id):
    """After sending to log channel, save the message ID."""
    await requests_col.update_one(
        {"user_id": user_id, "status": "pending", "log_message_id": None},
        {"$set": {"log_message_id": log_message_id, "log_chat_id": log_chat_id}},
        sort=[("created_at", -1)]
    )


async def update_request_status(log_message_id: int, status: str):
    """Update request status by log message ID."""
    await requests_col.update_one(
        {"log_message_id": log_message_id},
        {"$set": {"status": status}}
    )


async def delete_request_by_log_msg(log_message_id: int):
    """Delete request after completion (uploaded or rejected)."""
    await requests_col.delete_one({"log_message_id": log_message_id})


async def can_request(user_id: int) -> bool:
    """Check if user is on cooldown (1 request per 24 hours)."""
    doc = await requests_col.find_one(
        {"user_id": user_id},
        sort=[("created_at", -1)]
    )
    if not doc:
        return True
    last_time = doc.get("created_at")
    if not last_time:
        return True
    return datetime.utcnow() - last_time > timedelta(hours=24)