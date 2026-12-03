from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.core.config import settings
from app.integrations.video_library.client import VideoLibraryClient, UpstreamError
from app.integrations.video_library.service import VideoService

BASE_DIR = Path(__file__).resolve().parent

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.video_client = VideoLibraryClient()
    app.state.video_service = VideoService(app.state.video_client)
    yield
    await app.state.video_client.close()

app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "site_name": settings.site_name})

@app.get("/watch/{video_id}", response_class=HTMLResponse)
async def watch(request: Request, video_id: str):
    return templates.TemplateResponse("watch.html", {
        "request": request, "video_id": video_id, "site_name": settings.site_name,
        "embed_app_id": settings.embed_app_id,
    })

@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "service": settings.app_name}

@app.get("/api/v1/videos")
async def list_videos(request: Request, page: int = 1, per_page: int = 20, search: str | None = None):
    if page < 1:
        return JSONResponse({"error": "page must be at least 1"}, status_code=422)
    per_page = min(max(per_page, 1), settings.max_per_page)
    try:
        return await request.app.state.video_service.list_videos(page, per_page, search)
    except UpstreamError as exc:
        return JSONResponse({"error": "Video provider is temporarily unavailable", "detail": str(exc)}, status_code=502)

@app.get("/api/v1/videos/{video_id}")
async def get_video(request: Request, video_id: str):
    try:
        return await request.app.state.video_service.get_video(video_id)
    except UpstreamError as exc:
        return JSONResponse({"error": "Video provider is temporarily unavailable", "detail": str(exc)}, status_code=502)

@app.get("/api/v1/videos/{video_id}/embed")
async def get_embed(video_id: str):
    if not video_id or len(video_id) > 200 or any(c in video_id for c in '<>"\'/'):
        return JSONResponse({"error": "Invalid video ID"}, status_code=422)
    if not settings.embed_app_id:
        return JSONResponse({"error": "Playback is not configured"}, status_code=503)
    from urllib.parse import quote
    return {"video_id": video_id, "embed_url": f"{settings.provider_site_url}/?vl_embed={quote(video_id, safe='')}&app={quote(settings.embed_app_id, safe='')}"}
