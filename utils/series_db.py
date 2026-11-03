from motor.motor_asyncio import AsyncIOMotorClient
from config import DB_URI

client = AsyncIOMotorClient(DB_URI)
db = client["filterbot"]
series_col = db["series"]

# ── Save a new series ──────────────────────────────────────────────────────────
async def save_series(title, poster_file_id, description, seasons_data, keywords=None, episodes_data=None):
    title_lower = title.strip().lower()
    if keywords is None:
        keywords = []
    all_keywords = list(set([title_lower] + [k.strip().lower() for k in keywords if k.strip()]))
    set_data = {
        "title": title.strip(),
        "title_lower": title_lower,
        "poster_file_id": poster_file_id,
        "description": description,
        "seasons": seasons_data,
        "keywords": all_keywords
    }
    if episodes_data is not None:
        set_data["episodes"] = episodes_data

    await series_col.update_one(
        {"title_lower": title_lower},
        {"$set": set_data},
        upsert=True
    )

# ── Search series by keyword ───────────────────────────────────────────────────
# async def search_series(keyword):
#     keyword = keyword.strip().lower()
#     cursor = series_col.find({
#         "$or": [
#             {"keywords": {"$regex": keyword, "$options": "i"}},
#             {"title_lower": {"$regex": keyword, "$options": "i"}}
#         ]
#     })
#     return await cursor.to_list(length=10)

# normal searching.. first code




async def search_series(keyword):
    keyword = keyword.strip().lower()

    # Original exact/partial regex search
    cursor = series_col.find({
        "$or": [
            {"keywords": {"$regex": keyword, "$options": "i"}},
            {"title_lower": {"$regex": keyword, "$options": "i"}}
        ]
    })

    results = await cursor.to_list(length=10)

    # If results found, return normally
    if results:
        return results

    # NEW fallback sentence matching
    all_series = await series_col.find().to_list(length=100)

    matched = []

    for series in all_series:
        title = series.get("title_lower", "").lower()
        keywords = [k.lower() for k in series.get("keywords", [])]

        if title and title in keyword:
            matched.append(series)
            continue

        for kw in keywords:
            if kw in keyword:
                matched.append(series)
                break

    return matched[:10]




# async def search_series(keyword):
#     keyword = keyword.strip().lower()

#     all_series = await series_col.find().to_list(length=100)

#     matched = []

#     for series in all_series:
#         title = series.get("title_lower", "")

#         keywords = series.get("keywords", [])

#         # Match title inside user input
#         if title and title in keyword:
#             matched.append(series)
#             continue

#         # Match any saved keyword inside user input
#         for kw in keywords:
#             if kw.lower() in keyword:
#                 matched.append(series)
#                 break

#     return matched[:10]
# filter from sceentence working




# async def search_series(keyword):
#     keyword = keyword.strip().lower()

#     all_series = await series_col.find().to_list(length=100)

#     matched = []

#     for series in all_series:
#         title = series.get("title_lower", "").lower()
#         keywords = [k.lower() for k in series.get("keywords", [])]

#         found = False

#         # Match title both ways
#         if title and (
#             keyword in title or
#             title in keyword
#         ):
#             found = True

#         # Match keywords both ways
#         for kw in keywords:
#             if (
#                 keyword in kw or
#                 kw in keyword
#             ):
#                 found = True
#                 break

#         if found:
#             matched.append(series)

#     # Remove duplicates
#     unique_results = []
#     seen = set()

#     for item in matched:
#         key = item.get("title_lower")

#         if key not in seen:
#             seen.add(key)
#             unique_results.append(item)

#     return unique_results[:10]

# ── Get one series by title_lower ──────────────────────────────────────────────
async def get_series_by_title(title_lower):
    return await series_col.find_one({"title_lower": title_lower.strip().lower()})

# ── List all series ────────────────────────────────────────────────────────────
async def list_all_series():
    cursor = series_col.find({}, {"title": 1, "keywords": 1})
    return [(doc["title"], doc.get("keywords", [])) async for doc in cursor]

# ── Delete a series ────────────────────────────────────────────────────────────
async def delete_series(title_lower):
    result = await series_col.delete_one({"title_lower": title_lower.strip().lower()})
    return result.deleted_count > 0

# ── Edit: update title ─────────────────────────────────────────────────────────
async def update_series_title(title_lower, new_title):
    new_lower = new_title.strip().lower()
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$set": {"title": new_title.strip(), "title_lower": new_lower}}
    )
    return result.modified_count > 0

# ── Edit: update description ───────────────────────────────────────────────────
async def update_series_description(title_lower, new_desc):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$set": {"description": new_desc}}
    )
    return result.modified_count > 0

# ── Edit: update poster ────────────────────────────────────────────────────────
async def update_series_poster(title_lower, new_file_id):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$set": {"poster_file_id": new_file_id}}
    )
    return result.modified_count > 0

# ── Edit: add a season ─────────────────────────────────────────────────────────
async def add_season_to_series(title_lower, season_name, qualities_dict):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$set": {f"seasons.{season_name}": qualities_dict}}
    )
    return result.modified_count > 0

# ── Edit: remove a season ──────────────────────────────────────────────────────
async def remove_season_from_series(title_lower, season_name):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$unset": {f"seasons.{season_name}": ""}}
    )
    return result.modified_count > 0

# ── Edit: add a quality to a season ───────────────────────────────────────────
async def add_quality_to_season(title_lower, season_name, quality, link):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$set": {f"seasons.{season_name}.{quality}": link}}
    )
    return result.modified_count > 0

# ── Edit: remove a quality from a season ──────────────────────────────────────
async def remove_quality_from_season(title_lower, season_name, quality):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$unset": {f"seasons.{season_name}.{quality}": ""}}
    )
    return result.modified_count > 0

# ── Edit: add keyword ──────────────────────────────────────────────────────────
async def add_keyword_to_series(title_lower, keyword):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$addToSet": {"keywords": keyword.strip().lower()}}
    )
    return result.modified_count > 0

# ── Edit: remove keyword ───────────────────────────────────────────────────────
async def remove_keyword_from_series(title_lower, keyword):
    result = await series_col.update_one(
        {"title_lower": title_lower},
        {"$pull": {"keywords": keyword.strip().lower()}}
    )
    return result.modified_count > 0

# ── Edit: add/update an episode in a season ──────────────────────────────────
async def add_episode_to_series(title_lower, season_name, episode_name, qualities_dict):
    result = await series_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {f"episodes.{season_name}.{episode_name}": qualities_dict}}
    )
    return result.modified_count > 0

# ── Edit: remove an episode from a season ───────────────────────────────────
async def remove_episode_from_series(title_lower, season_name, episode_name):
    result = await series_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$unset": {f"episodes.{season_name}.{episode_name}": ""}}
    )
    return result.modified_count > 0

# ── Edit: add a quality to an episode ─────────────────────────────────────────
async def add_quality_to_episode(title_lower, season_name, episode_name, quality, link):
    result = await series_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$set": {f"episodes.{season_name}.{episode_name}.{quality}": link}}
    )
    return result.modified_count > 0

# ── Edit: remove a quality from an episode ──────────────────────────────────
async def remove_quality_from_episode(title_lower, season_name, episode_name, quality):
    result = await series_col.update_one(
        {"title_lower": title_lower.strip().lower()},
        {"$unset": {f"episodes.{season_name}.{episode_name}.{quality}": ""}}
    )
    return result.modified_count > 0
