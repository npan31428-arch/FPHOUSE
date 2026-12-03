from typing import Any
import time
from app.core.config import settings
from app.integrations.video_library.client import VideoLibraryClient

class VideoService:
    def __init__(self, client: VideoLibraryClient):
        self.client = client
        self._cache: dict[tuple, tuple[float, Any]] = {}

    async def list_videos(self, page: int, per_page: int, search: str | None = None):
        key = (page, per_page, (search or "").strip().lower())
        now = time.monotonic()
        cached = self._cache.get(key)
        if cached and cached[0] > now:
            return cached[1]
        raw = await self.client.list_videos(per_page=per_page, page=page)
        result = normalize_listing(raw)
        if search:
            term = search.strip().lower()
            result["items"] = [v for v in result["items"] if term in (v.get("title") or "").lower()]
            result["count"] = len(result["items"])
        self._cache[key] = (now + settings.cache_ttl_seconds, result)
        return result

    async def get_video(self, video_id: str):
        return normalize_video(await self.client.get_video(video_id))

def first(obj: dict, keys: tuple[str, ...], default=None):
    for key in keys:
        if obj.get(key) is not None:
            return obj[key]
    return default

def normalize_video(item: Any) -> dict:
    if not isinstance(item, dict):
        return {"id": str(item), "title": "Untitled video", "thumbnail": None, "raw": item}
    return {
        "id": str(first(item, ("id", "video_id", "ID", "slug"), "")),
        "title": str(first(item, ("title", "name", "post_title"), "Untitled video")),
        "thumbnail": first(item, ("thumbnail", "thumbnail_url", "image", "poster", "featured_image")),
        "description": first(item, ("description", "content", "excerpt"), ""),
        "duration": first(item, ("duration", "length")),
        "raw": item,
    }

def normalize_listing(raw: Any) -> dict:
    if isinstance(raw, list):
        items, total, pages = raw, len(raw), 1
    elif isinstance(raw, dict):
        source = first(raw, ("videos", "data", "items", "results"), [])
        if isinstance(source, dict):
            source = first(source, ("videos", "items", "results"), [])
        items = source if isinstance(source, list) else []
        total = first(raw, ("total", "total_items", "count"), len(items))
        pages = first(raw, ("total_pages", "pages", "last_page"), 1)
    else:
        items, total, pages = [], 0, 1
    normalized = [normalize_video(x) for x in items]
    return {"items": normalized, "count": len(normalized), "total": total, "total_pages": pages}
