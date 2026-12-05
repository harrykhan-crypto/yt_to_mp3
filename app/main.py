"""FastAPI application."""
import asyncio
import contextlib
import logging
import urllib.request
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import get_settings
from .converter import ConvertError, fetch_info
from .jobs import JobManager
from .ratelimit import RateLimiter
from .urls import normalize_youtube_url

logging.basicConfig(level=logging.INFO)
STATIC = Path(__file__).parent / "static"
SWEEP_EVERY = 600
CONVERT_LIMIT = 15  # conversions per IP per hour
INFO_LIMIT = 120  # link previews per IP per hour
POT_URL = "http://127.0.0.1:4416/ping"


def _pot_alive() -> bool:
    try:
        with urllib.request.urlopen(POT_URL, timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


class InfoIn(BaseModel):
    url: str


class ConvertIn(BaseModel):
    url: str
    format: str
    quality: int


def _url(raw: str) -> str:
    try:
        return normalize_youtube_url(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def client_ip(request: Request) -> str:
    """Fly puts the real visitor IP in Fly-Client-IP; fall back for local runs."""
    return (request.headers.get("fly-client-ip")
            or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown"))


def _limit(limiter: RateLimiter, request: Request, what: str) -> None:
    wait = limiter.hit(client_ip(request))
    if wait is not None:
        minutes = max(1, (wait + 59) // 60)
        raise HTTPException(status_code=429, detail=(
            f"You've reached the limit of {limiter.limit} {what} an hour. "
            f"Try again in {minutes} minute{'s' if minutes > 1 else ''}."))


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        async def sweeper():
            while True:
                await asyncio.sleep(SWEEP_EVERY)
                app.state.jobs.sweep()
        task = asyncio.create_task(sweeper())
        yield
        task.cancel()
        app.state.jobs.shutdown()

    app = FastAPI(title="TakeAudio", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.jobs = JobManager(settings)
    convert_limiter = RateLimiter(CONVERT_LIMIT, 3600)
    info_limiter = RateLimiter(INFO_LIMIT, 3600)

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "pot": _pot_alive()}

    @app.post("/api/info")
    async def info(body: InfoIn, request: Request):
        url = _url(body.url)
        _limit(info_limiter, request, "link checks")
        try:
            return await run_in_threadpool(fetch_info, url, settings)
        except ConvertError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/convert")
    def convert(body: ConvertIn, request: Request):
        url = _url(body.url)
        _limit(convert_limiter, request, "conversions")
        try:
            return {"job_id": app.state.jobs.submit(url, body.format, body.quality)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str):
        job = app.state.jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="This file has expired. Convert it again.")
        return job.public()

    @app.get("/api/jobs/{job_id}/file")
    def job_file(job_id: str):
        job = app.state.jobs.get(job_id)
        if not job or (job.status == "done" and not (job.path and job.path.exists())):
            raise HTTPException(status_code=404, detail="This file has expired. Convert it again.")
        if job.status != "done":
            raise HTTPException(status_code=409, detail="Not ready yet.")
        media = "audio/mpeg" if job.fmt == "mp3" else "video/mp4"
        return FileResponse(job.path, media_type=media, filename=job.filename)

    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app

