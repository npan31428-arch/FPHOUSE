import httpx
from urllib.parse import quote
from app.core.config import settings

class UpstreamError(Exception):
    pass

class VideoLibraryClient:
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=settings.provider_api_base_url.rstrip("/") + "/",
            timeout=settings.provider_timeout_seconds,
            headers={"Accept": "application/json"},
        )

    async def close(self):
        await self.client.aclose()

    def _headers(self):
        if not settings.provider_api_key:
            raise UpstreamError("Provider API credentials are not configured on the server.")
        return {"Authorization": f"Bearer {settings.provider_api_key}"}

    async def list_videos(self, per_page: int = 20, page: int = 1):
        try:
            response = await self.client.get("videos", params={"per_page": per_page, "page": page}, headers=self._headers())
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(f"Provider request failed: {type(exc).__name__}") from exc

    async def get_video(self, video_id: str):
        try:
            response = await self.client.get(f"videos/{quote(video_id, safe='')}", headers=self._headers())
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(f"Provider detail request failed: {type(exc).__name__}") from exc
