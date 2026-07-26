from motor.motor_asyncio import AsyncIOMotorClient
from config import DB_URI

client = AsyncIOMotorClient(DB_URI)
db = client["filterbot"]
trending_col = db["trending"]

# ── Save a trending series/movie reference ─────────────────────────────────────
async def save_trending(title_lower: str, position: int = 0, enabled: bool = True) -> bool:
    """Save or update a trending entry. Returns True if created."""
    result = await trending_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {
            "title_lower": title_lower.strip().lower(),
            "position": position,
            "enabled": enabled
        }},
        upsert=True
    )
    return result.upserted_id is not None

# ── Get trending item by title ─────────────────────────────────────────────────
async def get_trending_by_title(title_lower: str):
    return await trending_col.find_one({"title_lower": title_lower.strip().lower()})

# ── Get all trending items (enabled only or all) ───────────────────────────────
async def list_trending(enabled_only: bool = False):
    query = {}
    if enabled_only:
        query["enabled"] = True
    cursor = trending_col.find(query).sort("position", 1)
    return await cursor.to_list(length=None)

# ── Remove trending item ───────────────────────────────────────────────────────
async def remove_trending(title_lower: str) -> bool:
    result = await trending_col.delete_one({"title_lower": title_lower.strip().lower()})
    return result.deleted_count > 0

# ── Update position ────────────────────────────────────────────────────────────
async def update_trending_position(title_lower: str, position: int) -> bool:
    result = await trending_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {"position": position}}
    )
    return result.modified_count > 0

# ── Toggle enabled status ──────────────────────────────────────────────────────
async def toggle_trending_enabled(title_lower: str) -> bool:
    doc = await get_trending_by_title(title_lower)
    if not doc:
        return False
    new_enabled = not doc.get("enabled", True)
    result = await trending_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {"enabled": new_enabled}}
    )
    return result.modified_count > 0

# ── Get all trending titles (for admin selection) ──────────────────────────────
async def get_all_trending_titles() -> list:
    cursor = trending_col.find({}, {"title_lower": 1}).sort("position", 1)
    return [doc["title_lower"] async for doc in cursor]