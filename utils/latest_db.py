from motor.motor_asyncio import AsyncIOMotorClient
from config import DB_URI

client = AsyncIOMotorClient(DB_URI)
db = client["filterbot"]
latest_col = db["latest_uploads"]

# ── Save a latest uploads entry ────────────────────────────────────────────────
async def save_latest(title_lower: str, position: int = 0) -> bool:
    """Save or update a latest uploads entry. Returns True if created."""
    result = await latest_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {
            "title_lower": title_lower.strip().lower(),
            "position": position
        }},
        upsert=True
    )
    return result.upserted_id is not None

# ── Get latest item by title ───────────────────────────────────────────────────
async def get_latest_by_title(title_lower: str):
    return await latest_col.find_one({"title_lower": title_lower.strip().lower()})

# ── Get all latest uploads ─────────────────────────────────────────────────────
async def list_latest():
    cursor = latest_col.find({}).sort("position", 1)
    return await cursor.to_list(length=None)

# ── Remove latest uploads entry ────────────────────────────────────────────────
async def remove_latest(title_lower: str) -> bool:
    result = await latest_col.delete_one({"title_lower": title_lower.strip().lower()})
    return result.deleted_count > 0

# ── Update position ────────────────────────────────────────────────────────────
async def update_latest_position(title_lower: str, position: int) -> bool:
    result = await latest_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {"position": position}}
    )
    return result.modified_count > 0

# ── Get all latest titles (for admin selection) ────────────────────────────────
async def get_all_latest_titles() -> list:
    cursor = latest_col.find({}, {"title_lower": 1}).sort("position", 1)
    return [doc["title_lower"] async for doc in cursor]