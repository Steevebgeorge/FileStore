from aiohttp import web
import uuid
import io
import time
import asyncio
import logging
from bson import ObjectId
from utils.series_db import series_col
from utils.group_db import groups_col
from utils.trending_db import trending_col
from utils.latest_db import latest_col

logger = logging.getLogger(__name__)

# Keep active sessions in memory
ACTIVE_SESSIONS = set()
ADMIN_PASSWORD = "steeve6433"

# In-memory stats cache (TTL 5s)
_STATS_CACHE = {
    "timestamp": 0,
    "data": None
}
_STATS_CACHE_TTL = 5

def invalidate_stats_cache():
    _STATS_CACHE["timestamp"] = 0
    _STATS_CACHE["data"] = None

async def ensure_db_indexes():
    try:
        from utils.series_db import series_col
        from utils.group_db import groups_col
        from utils.trending_db import trending_col
        from utils.latest_db import latest_col
        from utils.request_db import requests_col
        from utils.db import filters_col
        
        await series_col.create_index("title_lower", background=True)
        await series_col.create_index("status", background=True)
        await series_col.create_index("keywords", background=True)
        await series_col.create_index([("_id", -1)], background=True)

        await groups_col.create_index("name_lower", background=True)
        await groups_col.create_index("keywords", background=True)

        await filters_col.create_index("keyword", background=True)

        await trending_col.create_index("position", background=True)
        await trending_col.create_index("title_lower", background=True)

        await latest_col.create_index("position", background=True)
        await latest_col.create_index("title_lower", background=True)

        await requests_col.create_index([("timestamp", -1)], background=True)
        await requests_col.create_index([("status", 1), ("timestamp", -1)], background=True)
        await requests_col.create_index("message_id", background=True)
        logger.info("Database indexes ensured successfully")
    except Exception as e:
        logger.warning(f"Error creating indexes: {e}")

routes = web.RouteTableDef()

# Auth Middleware Helper
def get_auth_token(request):
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    return auth_header.split(" ", 1)[1]

def check_auth(request):
    token = get_auth_token(request)
    if not token or token not in ACTIVE_SESSIONS:
        raise web.HTTPUnauthorized(text="Unauthorized: Session expired or invalid")
    return token

# --- AUTH ENDPOINTS ---

@routes.post("/api/login")
async def login_handler(request):
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid request payload"}, status=400)

    password = data.get("password")
    if password == ADMIN_PASSWORD:
        token = uuid.uuid4().hex
        ACTIVE_SESSIONS.add(token)
        return web.json_response({"token": token, "status": "success"})
    else:
        return web.json_response({"error": "Incorrect password"}, status=401)

@routes.post("/api/logout")
async def logout_handler(request):
    token = get_auth_token(request)
    if token in ACTIVE_SESSIONS:
        ACTIVE_SESSIONS.remove(token)
    return web.json_response({"status": "success"})

# --- STATS ENDPOINT ---

@routes.get("/api/stats")
async def stats_handler(request):
    check_auth(request)

    now = time.time()
    if _STATS_CACHE["data"] and (now - _STATS_CACHE["timestamp"]) < _STATS_CACHE_TTL:
        return web.json_response(_STATS_CACHE["data"])

    async def get_seasons_count():
        try:
            pipeline = [
                {"$project": {
                    "count": {
                        "$cond": [
                            {"$eq": [{"$type": "$seasons"}, "object"]},
                            {"$size": {"$objectToArray": "$seasons"}},
                            0
                        ]
                    }
                }},
                {"$group": {"_id": None, "total": {"$sum": "$count"}}}
            ]
            agg = await series_col.aggregate(pipeline).to_list(length=1)
            if agg:
                return agg[0].get("total", 0)
        except Exception:
            pass
        total_seasons = 0
        async for doc in series_col.find({}, {"seasons": 1}):
            seasons = doc.get("seasons")
            if isinstance(seasons, dict):
                total_seasons += len(seasons)
        return total_seasons

    async def get_episodes_count():
        try:
            total_episodes = 0
            async for doc in series_col.find({"episodes": {"$exists": True, "$ne": {}}}, {"episodes": 1}):
                eps = doc.get("episodes")
                if isinstance(eps, dict):
                    for s_eps in eps.values():
                        if isinstance(s_eps, dict):
                            total_episodes += len(s_eps)
            return total_episodes
        except Exception:
            return 0

    async def get_latest_5():
        latest_cursor = series_col.find(
            {},
            {"title": 1, "title_lower": 1, "status": 1, "poster_file_id": 1}
        ).sort("_id", -1).limit(5)
        latest_series = []
        async for s in latest_cursor:
            title = s.get("title", "Untitled")
            latest_series.append({
                "title": title,
                "title_lower": s.get("title_lower") or title.lower(),
                "status": s.get("status", "Ongoing"),
                "poster_file_id": s.get("poster_file_id", "")
            })
        return latest_series

    db = _get_db()
    from utils.db import filters_col
    from utils.request_db import requests_col

    (
        total_series,
        total_groups,
        ongoing_series,
        completed_series,
        total_seasons,
        total_episodes,
        total_trending,
        total_latest,
        latest_series,
        total_users,
        banned_users,
        pending_requests,
        queue_requests,
        uploaded_requests,
        rejected_requests,
        total_filters,
        total_fsub_channels,
        delete_timer,
    ) = await asyncio.gather(
        series_col.count_documents({}),
        groups_col.count_documents({}),
        series_col.count_documents({"status": "Ongoing"}),
        series_col.count_documents({"status": "Completed"}),
        get_seasons_count(),
        get_episodes_count(),
        trending_col.count_documents({}),
        latest_col.count_documents({}),
        get_latest_5(),
        db.total_users_count(),
        db.total_banned_count(),
        requests_col.count_documents({"status": "Pending"}),
        requests_col.count_documents({"status": "Queue"}),
        requests_col.count_documents({"status": "Uploaded"}),
        requests_col.count_documents({"status": "Rejected"}),
        filters_col.count_documents({}),
        db.fsub_data.count_documents({}),
        db.get_del_timer(),
        return_exceptions=True
    )

    payload = {
        "total_series": total_series if isinstance(total_series, int) else 0,
        "total_groups": total_groups if isinstance(total_groups, int) else 0,
        "ongoing_series": ongoing_series if isinstance(ongoing_series, int) else 0,
        "completed_series": completed_series if isinstance(completed_series, int) else 0,
        "total_seasons": total_seasons if isinstance(total_seasons, int) else 0,
        "total_episodes": total_episodes if isinstance(total_episodes, int) else 0,
        "total_trending": total_trending if isinstance(total_trending, int) else 0,
        "total_latest": total_latest if isinstance(total_latest, int) else 0,
        "latest_series": latest_series if isinstance(latest_series, list) else [],
        "total_users": total_users if isinstance(total_users, int) else 0,
        "banned_users": banned_users if isinstance(banned_users, int) else 0,
        "pending_requests": pending_requests if isinstance(pending_requests, int) else 0,
        "queue_requests": queue_requests if isinstance(queue_requests, int) else 0,
        "uploaded_requests": uploaded_requests if isinstance(uploaded_requests, int) else 0,
        "rejected_requests": rejected_requests if isinstance(rejected_requests, int) else 0,
        "total_filters": total_filters if isinstance(total_filters, int) else 0,
        "total_fsub_channels": total_fsub_channels if isinstance(total_fsub_channels, int) else 0,
        "delete_timer": delete_timer if isinstance(delete_timer, int) else 0,
    }

    _STATS_CACHE["timestamp"] = now
    _STATS_CACHE["data"] = payload

    return web.json_response(payload)

# --- SERIES CRUD ENDPOINTS ---

@routes.get("/api/series")
async def get_series_handler(request):
    check_auth(request)
    
    query_params = request.query
    search_q = query_params.get("q", "").strip().lower()
    status_filter = query_params.get("status", "").strip()

    filter_query = {}
    if search_q:
        filter_query["$or"] = [
            {"title_lower": {"$regex": search_q, "$options": "i"}},
            {"keywords": {"$regex": search_q, "$options": "i"}}
        ]
    if status_filter in ["Ongoing", "Completed"]:
        filter_query["status"] = status_filter

    cursor = series_col.find(filter_query).sort("title", 1)
    series_list = []
    async for s in cursor:
        seasons = s.get("seasons", {})
        title = s.get("title", "")
        series_list.append({
            "title": title,
            "title_lower": s.get("title_lower") or title.lower(),
            "description": s.get("description", ""),
            "poster_file_id": s.get("poster_file_id", ""),
            "status": s.get("status", "Ongoing"),
            "seasons_count": len(seasons) if isinstance(seasons, dict) else 0,
            "seasons": seasons,
            "episodes": s.get("episodes", {}),
            "keywords": s.get("keywords", [])
        })

    return web.json_response(series_list)

@routes.post("/api/series/add")
async def add_series_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    title = data.get("title", "").strip()
    if not title:
        return web.json_response({"error": "Title is required"}, status=400)

    title_lower = title.lower()
    existing = await series_col.find_one({"title_lower": title_lower})
    if existing:
        return web.json_response({"error": "A series with this name already exists"}, status=400)

    poster_file_id = data.get("poster_file_id", "").strip()
    description = data.get("description", "").strip()
    status = data.get("status", "Ongoing")
    seasons = data.get("seasons", {})
    episodes = data.get("episodes", {})
    keywords = data.get("keywords", [])

    # Ensure keywords includes title_lower
    all_keywords = list(set([title_lower] + [k.strip().lower() for k in keywords if k.strip()]))

    await series_col.insert_one({
        "title": title,
        "title_lower": title_lower,
        "poster_file_id": poster_file_id,
        "description": description,
        "status": status,
        "seasons": seasons,
        "episodes": episodes,
        "keywords": all_keywords
    })
    invalidate_stats_cache()

    return web.json_response({"status": "success", "title_lower": title_lower})

@routes.put("/api/series/edit/{title_lower}")
async def edit_series_handler(request):
    check_auth(request)
    old_title_lower = request.match_info["title_lower"]
    
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    title = data.get("title", "").strip()
    if not title:
        return web.json_response({"error": "Title is required"}, status=400)

    new_title_lower = title.lower()

    # If renaming, make sure the new name isn't already taken
    if old_title_lower != new_title_lower:
        existing = await series_col.find_one({"title_lower": new_title_lower})
        if existing:
            return web.json_response({"error": "A series with the new name already exists"}, status=400)

    poster_file_id = data.get("poster_file_id", "").strip()
    description = data.get("description", "").strip()
    status = data.get("status", "Ongoing")
    seasons = data.get("seasons", {})
    keywords = data.get("keywords", [])

    # Ensure keywords includes new_title_lower
    all_keywords = list(set([new_title_lower] + [k.strip().lower() for k in keywords if k.strip()]))

    update_fields = {
        "title": title,
        "title_lower": new_title_lower,
        "poster_file_id": poster_file_id,
        "description": description,
        "status": status,
        "seasons": seasons,
        "keywords": all_keywords
    }
    if "episodes" in data:
        update_fields["episodes"] = data["episodes"]

    # Perform updates on the document
    await series_col.update_one(
        {"title_lower": old_title_lower},
        {"$set": update_fields}
    )
    invalidate_stats_cache()

    # Cascading Update: If title_lower changed, update references in groups
    if old_title_lower != new_title_lower:
        await groups_col.update_many(
            {"series": old_title_lower},
            {"$set": {"series.$[elem]": new_title_lower}},
            array_filters=[{"elem": old_title_lower}]
        )

    return web.json_response({"status": "success", "title_lower": new_title_lower})

@routes.delete("/api/series/delete/{title_lower}")
async def delete_series_handler(request):
    check_auth(request)
    title_lower = request.match_info["title_lower"]

    # Delete the series
    result = await series_col.delete_one({"title_lower": title_lower})
    if result.deleted_count > 0:
        invalidate_stats_cache()
        # Also clean up references in groups
        await groups_col.update_many(
            {"series": title_lower},
            {"$pull": {"series": title_lower}}
        )
        return web.json_response({"status": "success"})
    else:
        return web.json_response({"error": "Series not found"}, status=404)


@routes.post("/api/series/{title_lower}/episodes/add")
async def add_series_episode_handler(request):
    check_auth(request)
    import urllib.parse
    title_lower = urllib.parse.unquote(request.match_info["title_lower"]).strip().lower()
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    season = data.get("season", "").strip()
    episode = data.get("episode", "").strip()
    qualities = data.get("qualities", {})

    if not season or not episode or not qualities:
        return web.json_response({"error": "season, episode, and qualities are required"}, status=400)

    from utils.series_db import add_episode_to_series
    success = await add_episode_to_series(title_lower, season, episode, qualities)
    if success:
        invalidate_stats_cache()
        return web.json_response({"status": "success", "season": season, "episode": episode})
    return web.json_response({"error": "Series not found or update failed"}, status=404)

@routes.delete("/api/series/{title_lower}/episodes/{season}/{episode}")
async def delete_series_episode_handler(request):
    check_auth(request)
    import urllib.parse
    title_lower = urllib.parse.unquote(request.match_info["title_lower"]).strip().lower()
    season = urllib.parse.unquote(request.match_info["season"]).strip()
    episode = urllib.parse.unquote(request.match_info["episode"]).strip()

    from utils.series_db import remove_episode_from_series
    success = await remove_episode_from_series(title_lower, season, episode)
    if success:
        invalidate_stats_cache()
        return web.json_response({"status": "success"})
    return web.json_response({"error": "Episode not found"}, status=404)

@routes.post("/api/series/{title_lower}/episodes/quality/add")
async def add_series_episode_quality_handler(request):
    check_auth(request)
    import urllib.parse
    title_lower = urllib.parse.unquote(request.match_info["title_lower"]).strip().lower()
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    season = data.get("season", "").strip()
    episode = data.get("episode", "").strip()
    quality = data.get("quality", "").strip()
    link = data.get("link", "").strip()

    if not season or not episode or not quality or not link:
        return web.json_response({"error": "season, episode, quality, and link are required"}, status=400)

    from utils.series_db import add_quality_to_episode
    success = await add_quality_to_episode(title_lower, season, episode, quality, link)
    if success:
        invalidate_stats_cache()
        return web.json_response({"status": "success", "season": season, "episode": episode, "quality": quality})
    return web.json_response({"error": "Series or episode not found or update failed"}, status=404)

@routes.delete("/api/series/{title_lower}/episodes/{season}/{episode}/quality/{quality}")
async def delete_series_episode_quality_handler(request):
    check_auth(request)
    import urllib.parse
    title_lower = urllib.parse.unquote(request.match_info["title_lower"]).strip().lower()
    season = urllib.parse.unquote(request.match_info["season"]).strip()
    episode = urllib.parse.unquote(request.match_info["episode"]).strip()
    quality = urllib.parse.unquote(request.match_info["quality"]).strip()

    from utils.series_db import remove_quality_from_episode
    success = await remove_quality_from_episode(title_lower, season, episode, quality)
    if success:
        invalidate_stats_cache()
        return web.json_response({"status": "success"})
    return web.json_response({"error": "Quality not found"}, status=404)


# --- GROUPS CRUD ENDPOINTS ---

@routes.get("/api/groups")
async def get_groups_handler(request):
    check_auth(request)

    cursor = groups_col.find({}).sort("name", 1)
    groups_list = []
    async for g in cursor:
        groups_list.append({
            "name": g.get("name", ""),
            "name_lower": g.get("name_lower", ""),
            "description": g.get("description", ""),
            "poster_file_id": g.get("poster_file_id", ""),
            "series": g.get("series", []), # List of series title_lower strings
            "keywords": g.get("keywords", [])
        })

    return web.json_response(groups_list)

@routes.post("/api/groups/add")
async def add_group_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    name = data.get("name", "").strip()
    if not name:
        return web.json_response({"error": "Group name is required"}, status=400)

    name_lower = name.lower()
    existing = await groups_col.find_one({"name_lower": name_lower})
    if existing:
        return web.json_response({"error": "A group with this name already exists"}, status=400)

    poster_file_id = data.get("poster_file_id", "").strip()
    description = data.get("description", "").strip()
    series = data.get("series", [])
    keywords = data.get("keywords", [])

    all_keywords = list(set([name_lower] + [k.strip().lower() for k in keywords if k.strip()]))

    await groups_col.insert_one({
        "name": name,
        "name_lower": name_lower,
        "poster_file_id": poster_file_id,
        "description": description,
        "series": series,
        "keywords": all_keywords
    })

    return web.json_response({"status": "success"})

@routes.put("/api/groups/edit/{name_lower}")
async def edit_group_handler(request):
    check_auth(request)
    old_name_lower = request.match_info["name_lower"]

    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    name = data.get("name", "").strip()
    if not name:
        return web.json_response({"error": "Group name is required"}, status=400)

    new_name_lower = name.lower()

    if old_name_lower != new_name_lower:
        existing = await groups_col.find_one({"name_lower": new_name_lower})
        if existing:
            return web.json_response({"error": "A group with the new name already exists"}, status=400)

    poster_file_id = data.get("poster_file_id", "").strip()
    description = data.get("description", "").strip()
    series = data.get("series", [])
    keywords = data.get("keywords", [])

    all_keywords = list(set([new_name_lower] + [k.strip().lower() for k in keywords if k.strip()]))

    await groups_col.update_one(
        {"name_lower": old_name_lower},
        {"$set": {
            "name": name,
            "name_lower": new_name_lower,
            "poster_file_id": poster_file_id,
            "description": description,
            "series": series,
            "keywords": all_keywords
        }}
    )

    return web.json_response({"status": "success"})

@routes.delete("/api/groups/delete/{name_lower}")
async def delete_group_handler(request):
    check_auth(request)
    name_lower = request.match_info["name_lower"]

    result = await groups_col.delete_one({"name_lower": name_lower})
    if result.deleted_count > 0:
        return web.json_response({"status": "success"})
    else:
        return web.json_response({"error": "Group not found"}, status=404)

# --- UPLOAD ENDPOINT ---

@routes.post("/api/upload_poster")
async def upload_poster_handler(request):
    check_auth(request)
    
    bot = request.app.get("bot")
    if not bot:
        return web.json_response({"error": "Telegram Bot client not loaded in server context"}, status=500)

    try:
        reader = await request.multipart()
        field = await reader.next()
        
        if not field or field.name != "poster":
            return web.json_response({"error": "Field 'poster' is required"}, status=400)

        filename = field.filename
        file_bytes = await field.read()
        
        if not file_bytes:
            return web.json_response({"error": "Empty file received"}, status=400)

        # Use BytesIO to stream the file directly to Pyrogram without writing to disk
        bio = io.BytesIO(file_bytes)
        bio.name = filename
        
        # Send the photo to the DB channel
        sent_msg = await bot.send_photo(
            chat_id=bot.db_channel.id,
            photo=bio,
            caption=f"Uploaded via Admin Dashboard\nFilename: {filename}"
        )
        
        # Extract file_id
        if sent_msg.photo:
            file_id = sent_msg.photo.file_id
            return web.json_response({"status": "success", "file_id": file_id})
        else:
            return web.json_response({"error": "Failed to upload photo to Telegram"}, status=500)

    except Exception as e:
        logger.error(f"Error in upload_poster_handler: {e}", exc_info=True)
        return web.json_response({"error": f"Upload failed: {str(e)}"}, status=500)

# --- TRENDING CRUD ENDPOINTS ---

@routes.get("/api/trending")
async def get_trending_handler(request):
    check_auth(request)
    
    query_params = request.query
    search_q = query_params.get("q", "").strip().lower()
    enabled_filter = query_params.get("enabled", "").strip()

    filter_query = {}
    if search_q:
        filter_query["title_lower"] = {"$regex": search_q, "$options": "i"}
    if enabled_filter in ["true", "false"]:
        filter_query["enabled"] = enabled_filter == "true"

    cursor = trending_col.find(filter_query).sort("position", 1)
    items = await cursor.to_list(length=500)
    if not items:
        return web.json_response([])

    title_lowers = [item.get("title_lower") for item in items if item.get("title_lower")]
    series_map = {}
    if title_lowers:
        series_cursor = series_col.find(
            {"title_lower": {"$in": title_lowers}},
            {"title": 1, "description": 1, "poster_file_id": 1, "title_lower": 1}
        )
        async for s in series_cursor:
            series_map[s.get("title_lower")] = s

    trending_list = []
    for item in items:
        content_data = series_map.get(item.get("title_lower"))
        if content_data:
            trending_list.append({
                "_id": str(item["_id"]),
                "content_id": item.get("title_lower"),
                "content_type": "series",
                "title": content_data.get("title", "Unknown"),
                "description": content_data.get("description", ""),
                "poster_file_id": content_data.get("poster_file_id", ""),
                "order": item.get("position", 0),
                "enabled": item.get("enabled", True)
            })

    return web.json_response(trending_list)

@routes.post("/api/trending/add")
async def add_trending_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    content_id = data.get("content_id", "").strip()
    content_type = data.get("content_type", "series").strip()
    
    if not content_id:
        return web.json_response({"error": "Content ID is required"}, status=400)

    # Check if content exists
    if content_type == "series":
        existing_content = await series_col.find_one({"title_lower": content_id})
        if not existing_content:
            return web.json_response({"error": "Series not found"}, status=404)

    # Check if already in trending
    existing_trending = await trending_col.find_one({"title_lower": content_id})
    if existing_trending:
        return web.json_response({"error": "This content is already in trending"}, status=400)

    # Get next position number
    last_item = await trending_col.find_one({}, sort=[("position", -1)])
    next_position = (last_item.get("position", 0) + 1) if last_item else 1

    await trending_col.insert_one({
        "title_lower": content_id,
        "position": next_position,
        "enabled": True
    })

    return web.json_response({"status": "success"})

@routes.post("/api/trending/{item_id}/toggle")
async def toggle_trending_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]
    
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    enabled = data.get("enabled", True)

    result = await trending_col.update_one(
        {"_id": ObjectId(item_id)},
        {"$set": {"enabled": enabled}}
    )

    if result.modified_count > 0:
        return web.json_response({"status": "success"})
    else:
        return web.json_response({"error": "Item not found"}, status=404)

@routes.post("/api/trending/{item_id}/move-up")
async def move_trending_up_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]
    
    # Find the current item
    current_item = await trending_col.find_one({"_id": ObjectId(item_id)})
    if not current_item:
        return web.json_response({"error": "Item not found"}, status=404)
    
    current_position = current_item.get("position", 0)
    
    # Find the item with the next lower position
    prev_item = await trending_col.find_one(
        {"position": {"$lt": current_position}},
        sort=[("position", -1)]
    )
    
    if prev_item:
        prev_position = prev_item.get("position", 0)
        
        # Swap positions
        await trending_col.update_one(
            {"_id": ObjectId(item_id)},
            {"$set": {"position": prev_position}}
        )
        await trending_col.update_one(
            {"_id": prev_item["_id"]},
            {"$set": {"position": current_position}}
        )
    
    return web.json_response({"status": "success"})

@routes.post("/api/trending/{item_id}/move-down")
async def move_trending_down_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]
    
    # Find the current item
    current_item = await trending_col.find_one({"_id": ObjectId(item_id)})
    if not current_item:
        return web.json_response({"error": "Item not found"}, status=404)
    
    current_position = current_item.get("position", 0)
    
    # Find the item with the next higher position
    next_item = await trending_col.find_one(
        {"position": {"$gt": current_position}},
        sort=[("position", 1)]
    )
    
    if next_item:
        next_position = next_item.get("position", 0)
        
        # Swap positions
        await trending_col.update_one(
            {"_id": ObjectId(item_id)},
            {"$set": {"position": next_position}}
        )
        await trending_col.update_one(
            {"_id": next_item["_id"]},
            {"$set": {"position": current_position}}
        )
    
    return web.json_response({"status": "success"})

@routes.delete("/api/trending/{item_id}")
async def delete_trending_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]

    result = await trending_col.delete_one({"_id": ObjectId(item_id)})
    if result.deleted_count > 0:
        return web.json_response({"status": "success"})
    else:
        return web.json_response({"error": "Item not found"}, status=404)

# --- LATEST UPLOADS CRUD ENDPOINTS ---

@routes.get("/api/latest")
async def get_latest_handler(request):
    check_auth(request)
    
    query_params = request.query
    search_q = query_params.get("q", "").strip().lower()

    filter_query = {}
    if search_q:
        filter_query["title_lower"] = {"$regex": search_q, "$options": "i"}

    cursor = latest_col.find(filter_query).sort("position", 1)
    items = await cursor.to_list(length=500)
    if not items:
        return web.json_response([])

    title_lowers = [item.get("title_lower") for item in items if item.get("title_lower")]
    series_map = {}
    if title_lowers:
        series_cursor = series_col.find(
            {"title_lower": {"$in": title_lowers}},
            {"title": 1, "description": 1, "poster_file_id": 1, "title_lower": 1}
        )
        async for s in series_cursor:
            series_map[s.get("title_lower")] = s

    latest_list = []
    for item in items:
        content_data = series_map.get(item.get("title_lower"))
        if content_data:
            latest_list.append({
                "_id": str(item["_id"]),
                "content_id": item.get("title_lower"),
                "content_type": "series",
                "title": content_data.get("title", "Unknown"),
                "description": content_data.get("description", ""),
                "poster_file_id": content_data.get("poster_file_id", ""),
                "order": item.get("position", 0),
                "enabled": item.get("enabled", True)
            })

    return web.json_response(latest_list)

@routes.post("/api/latest/add")
async def add_latest_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    content_id = data.get("content_id", "").strip()
    content_type = data.get("content_type", "series").strip()
    
    if not content_id:
        return web.json_response({"error": "Content ID is required"}, status=400)

    # Check if content exists
    if content_type == "series":
        existing_content = await series_col.find_one({"title_lower": content_id})
        if not existing_content:
            return web.json_response({"error": "Series not found"}, status=404)

    # Check if already in latest uploads
    existing_latest = await latest_col.find_one({"title_lower": content_id})
    if existing_latest:
        return web.json_response({"error": "This content is already in latest uploads"}, status=400)

    # Get next position number
    last_item = await latest_col.find_one({}, sort=[("position", -1)])
    next_position = (last_item.get("position", 0) + 1) if last_item else 1

    await latest_col.insert_one({
        "title_lower": content_id,
        "position": next_position,
        "enabled": True  # Add enabled field for consistency
    })

    return web.json_response({"status": "success"})

@routes.post("/api/latest/{item_id}/toggle")
async def toggle_latest_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]
    
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    enabled = data.get("enabled", True)

    result = await latest_col.update_one(
        {"_id": ObjectId(item_id)},
        {"$set": {"enabled": enabled}}
    )

    if result.modified_count > 0:
        return web.json_response({"status": "success"})
    else:
        return web.json_response({"error": "Item not found"}, status=404)

@routes.post("/api/latest/{item_id}/move-up")
async def move_latest_up_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]
    
    # Find the current item
    current_item = await latest_col.find_one({"_id": ObjectId(item_id)})
    if not current_item:
        return web.json_response({"error": "Item not found"}, status=404)
    
    current_position = current_item.get("position", 0)
    
    # Find the item with the next lower position
    prev_item = await latest_col.find_one(
        {"position": {"$lt": current_position}},
        sort=[("position", -1)]
    )
    
    if prev_item:
        prev_position = prev_item.get("position", 0)
        
        # Swap positions
        await latest_col.update_one(
            {"_id": ObjectId(item_id)},
            {"$set": {"position": prev_position}}
        )
        await latest_col.update_one(
            {"_id": prev_item["_id"]},
            {"$set": {"position": current_position}}
        )
    
    return web.json_response({"status": "success"})

@routes.post("/api/latest/{item_id}/move-down")
async def move_latest_down_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]
    
    # Find the current item
    current_item = await latest_col.find_one({"_id": ObjectId(item_id)})
    if not current_item:
        return web.json_response({"error": "Item not found"}, status=404)
    
    current_position = current_item.get("position", 0)
    
    # Find the item with the next higher position
    next_item = await latest_col.find_one(
        {"position": {"$gt": current_position}},
        sort=[("position", 1)]
    )
    
    if next_item:
        next_position = next_item.get("position", 0)
        
        # Swap positions
        await latest_col.update_one(
            {"_id": ObjectId(item_id)},
            {"$set": {"position": next_position}}
        )
        await latest_col.update_one(
            {"_id": next_item["_id"]},
            {"$set": {"position": current_position}}
        )
    
    return web.json_response({"status": "success"})

@routes.delete("/api/latest/{item_id}")
async def delete_latest_handler(request):
    check_auth(request)
    item_id = request.match_info["item_id"]

    result = await latest_col.delete_one({"_id": ObjectId(item_id)})
    if result.deleted_count > 0:
        return web.json_response({"status": "success"})
    else:
        return web.json_response({"error": "Item not found"}, status=404)

# ---------------------------------------------------------------------------
# ADDITIONAL API ENDPOINTS FOR FLUTTER MOBILE DASHBOARD
# All endpoints follow existing auth pattern (Bearer token via check_auth)
# No existing bot logic is modified — only new read/write API surface added.
# ---------------------------------------------------------------------------

# Lazy DB accessor — avoids circular import (database.py imports bot.Bot)
def _get_db():
    from database.database import Rohit
    from config import DB_URI, DB_NAME
    if not hasattr(_get_db, '_instance'):
        _get_db._instance = Rohit(DB_URI, DB_NAME)
    return _get_db._instance

# --- FILTERS ENDPOINTS ---

@routes.get("/api/filters")
async def get_filters_handler(request):
    check_auth(request)
    from utils.db import filters_col
    search_q = request.query.get("q", "").strip().lower()
    filter_query = {}
    if search_q:
        filter_query["keyword"] = {"$regex": search_q, "$options": "i"}
    cursor = filters_col.find(filter_query).sort("keyword", 1)
    result = []
    async for f in cursor:
        result.append({
            "keyword": f.get("keyword", ""),
            "caption": f.get("caption", ""),
            "media_type": f.get("media_type", ""),
            "file_id": f.get("file_id", ""),
            "buttons": f.get("buttons", []),
        })
    return web.json_response(result)

@routes.post("/api/filters/add")
async def add_filter_handler(request):
    check_auth(request)
    from utils.db import filters_col
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    keyword = data.get("keyword", "").strip().lower()
    if not keyword:
        return web.json_response({"error": "Keyword is required"}, status=400)

    filter_doc = {
        "keyword": keyword,
        "caption": data.get("caption", "").strip(),
        "media_type": data.get("media_type", ""),
        "file_id": data.get("file_id", ""),
        "buttons": data.get("buttons", []),
    }
    await filters_col.update_one(
        {"keyword": keyword},
        {"$set": filter_doc},
        upsert=True
    )
    return web.json_response({"status": "success"})

@routes.put("/api/filters/edit/{keyword}")
async def edit_filter_handler(request):
    check_auth(request)
    from utils.db import filters_col
    old_keyword = request.match_info["keyword"].lower()
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    new_keyword = data.get("keyword", old_keyword).strip().lower()
    # If keyword changes, delete old and insert new
    if old_keyword != new_keyword:
        await filters_col.delete_one({"keyword": old_keyword})
    filter_doc = {
        "keyword": new_keyword,
        "caption": data.get("caption", "").strip(),
        "media_type": data.get("media_type", ""),
        "file_id": data.get("file_id", ""),
        "buttons": data.get("buttons", []),
    }
    await filters_col.update_one(
        {"keyword": new_keyword},
        {"$set": filter_doc},
        upsert=True
    )
    return web.json_response({"status": "success"})

@routes.delete("/api/filters/delete/{keyword}")
async def delete_filter_handler(request):
    check_auth(request)
    from utils.db import filters_col
    keyword = request.match_info["keyword"].lower()
    result = await filters_col.delete_one({"keyword": keyword})
    if result.deleted_count > 0:
        return web.json_response({"status": "success"})
    return web.json_response({"error": "Filter not found"}, status=404)

@routes.delete("/api/filters/delete_all")
async def delete_all_filters_handler(request):
    check_auth(request)
    from utils.db import filters_col
    await filters_col.delete_many({})
    return web.json_response({"status": "success"})

# --- USERS ENDPOINTS ---

@routes.get("/api/users/count")
async def get_user_count_handler(request):
    check_auth(request)
    total_users = await _get_db().total_users_count()
    banned = await _get_db().total_banned_count()
    return web.json_response({
        "total_users": total_users,
        "banned_users": banned,
    })

# --- BANNED USERS ENDPOINTS ---

@routes.get("/api/banned")
async def get_banned_users_handler(request):
    check_auth(request)
    banned_ids = await _get_db().get_ban_users()
    result = []
    for uid in banned_ids:
        result.append({"user_id": uid})
    return web.json_response(result)

@routes.post("/api/banned/ban")
async def ban_user_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    user_id = data.get("user_id")
    if not user_id:
        return web.json_response({"error": "user_id is required"}, status=400)
    try:
        uid = int(user_id)
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid user_id"}, status=400)
    await _get_db().add_ban_user(uid)
    return web.json_response({"status": "success"})

@routes.post("/api/banned/unban")
async def unban_user_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    user_id = data.get("user_id")
    if not user_id:
        return web.json_response({"error": "user_id is required"}, status=400)
    try:
        uid = int(user_id)
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid user_id"}, status=400)
    await _get_db().del_ban_user(uid)
    return web.json_response({"status": "success"})

@routes.post("/api/banned/unban_all")
async def unban_all_handler(request):
    check_auth(request)
    banned_ids = await _get_db().get_ban_users()
    for uid in banned_ids:
        await _get_db().del_ban_user(uid)
    return web.json_response({"status": "success", "removed": len(banned_ids)})

# --- ADMINS ENDPOINTS ---

@routes.get("/api/admins")
async def get_admins_handler(request):
    check_auth(request)
    admin_ids = await _get_db().get_all_admins()
    result = [{"user_id": uid} for uid in admin_ids]
    return web.json_response(result)

@routes.post("/api/admins/add")
async def add_admin_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    user_id = data.get("user_id")
    if not user_id:
        return web.json_response({"error": "user_id is required"}, status=400)
    try:
        uid = int(user_id)
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid user_id"}, status=400)
    await _get_db().add_admin(uid)
    return web.json_response({"status": "success"})

@routes.delete("/api/admins/remove/{user_id}")
async def remove_admin_handler(request):
    check_auth(request)
    try:
        uid = int(request.match_info["user_id"])
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid user_id"}, status=400)
    await _get_db().del_admin(uid)
    return web.json_response({"status": "success"})

@routes.delete("/api/admins/remove_all")
async def remove_all_admins_handler(request):
    check_auth(request)
    admin_ids = await _get_db().get_all_admins()
    for uid in admin_ids:
        await _get_db().del_admin(uid)
    return web.json_response({"status": "success", "removed": len(admin_ids)})

# --- FORCE-SUB CHANNEL ENDPOINTS ---

@routes.get("/api/fsub/channels")
async def get_fsub_channels_handler(request):
    check_auth(request)
    channels = await _get_db().get_all_channels_with_modes()
    return web.json_response(channels)

@routes.post("/api/fsub/add")
async def add_fsub_channel_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    channel_id = data.get("channel_id")
    if not channel_id:
        return web.json_response({"error": "channel_id is required"}, status=400)
    try:
        cid = int(channel_id)
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid channel_id"}, status=400)
    await _get_db().add_channel(cid)
    mode = data.get("mode", "off")
    await _get_db().set_channel_mode(cid, mode)
    return web.json_response({"status": "success"})

@routes.delete("/api/fsub/remove/{channel_id}")
async def remove_fsub_channel_handler(request):
    check_auth(request)
    try:
        cid = int(request.match_info["channel_id"])
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid channel_id"}, status=400)
    await _get_db().rem_channel(cid)
    return web.json_response({"status": "success"})

@routes.delete("/api/fsub/remove_all")
async def remove_all_fsub_channels_handler(request):
    check_auth(request)
    channel_ids = await _get_db().show_channels()
    for cid in channel_ids:
        await _get_db().rem_channel(cid)
    return web.json_response({"status": "success", "removed": len(channel_ids)})

@routes.post("/api/fsub/set_mode/{channel_id}")
async def set_fsub_mode_handler(request):
    check_auth(request)
    try:
        cid = int(request.match_info["channel_id"])
    except (ValueError, TypeError):
        return web.json_response({"error": "Invalid channel_id"}, status=400)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    mode = data.get("mode", "off")
    if mode not in ("on", "off"):
        return web.json_response({"error": "mode must be 'on' or 'off'"}, status=400)
    await _get_db().set_channel_mode(cid, mode)
    return web.json_response({"status": "success"})

# --- AUTO-DELETE TIMER ENDPOINTS ---

@routes.get("/api/settings/delete_timer")
async def get_delete_timer_handler(request):
    check_auth(request)
    value = await _get_db().get_del_timer()
    return web.json_response({"delete_timer": value})

@routes.post("/api/settings/delete_timer")
async def set_delete_timer_handler(request):
    check_auth(request)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    value = data.get("value")
    if value is None:
        return web.json_response({"error": "value is required"}, status=400)
    try:
        seconds = int(value)
    except (ValueError, TypeError):
        return web.json_response({"error": "value must be an integer (seconds)"}, status=400)
    if seconds < 0:
        return web.json_response({"error": "value must be >= 0"}, status=400)
    await _get_db().set_del_timer(seconds)
    return web.json_response({"status": "success", "delete_timer": seconds})

# --- REQUESTS ENDPOINTS ---
# Requests are stored in the requests collection (utils/request_db.py)

@routes.get("/api/requests")
async def get_requests_handler(request):
    check_auth(request)
    from utils.request_db import requests_col
    status_filter = request.query.get("status", "").strip()
    search_q = request.query.get("q", "").strip()
    filter_query = {}
    if status_filter:
        filter_query["status"] = status_filter
    if search_q:
        filter_query["keyword"] = {"$regex": search_q, "$options": "i"}
    cursor = requests_col.find(filter_query).sort("timestamp", -1).limit(200)
    result = []
    async for r in cursor:
        result.append({
            "message_id": r.get("message_id", 0),
            "chat_id": r.get("chat_id", 0),
            "keyword": r.get("keyword", ""),
            "user_id": r.get("user_id", 0),
            "name": r.get("name", ""),
            "username": r.get("username", ""),
            "status": r.get("status", "Pending"),
            "timestamp": r.get("timestamp", "").isoformat() if r.get("timestamp") else "",
        })
    return web.json_response(result)

@routes.post("/api/requests/update_status")
async def update_request_status_handler(request):
    check_auth(request)
    from utils.request_db import requests_col
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    message_id = data.get("message_id")
    new_status = data.get("status")
    if not message_id or not new_status:
        return web.json_response({"error": "message_id and status are required"}, status=400)
    valid_statuses = ["Pending", "Queue", "Uploading", "Uploaded", "Available",
                      "Rejected", "Cancelled", "On Hold", "Need Info"]
    if new_status not in valid_statuses:
        return web.json_response({"error": f"Invalid status. Must be one of: {valid_statuses}"}, status=400)
    result = await requests_col.update_one(
        {"message_id": int(message_id)},
        {"$set": {"status": new_status}}
    )
    if result.matched_count > 0:
        return web.json_response({"status": "success"})
    return web.json_response({"error": "Request not found"}, status=404)

@routes.get("/api/requests/stats")
async def get_requests_stats_handler(request):
    check_auth(request)
    from utils.request_db import requests_col
    total = await requests_col.count_documents({})
    pending = await requests_col.count_documents({"status": "Pending"})
    queue = await requests_col.count_documents({"status": "Queue"})
    uploaded = await requests_col.count_documents({"status": "Uploaded"})
    rejected = await requests_col.count_documents({"status": "Rejected"})
    return web.json_response({
        "total": total,
        "pending": pending,
        "queue": queue,
        "uploaded": uploaded,
        "rejected": rejected,
    })
