"""FastAPI application."""
import asyncio
import contextlib
import logging
import urllib.request
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .auth import COOKIE, MAX_AGE, check_code, is_authed, make_token, require_auth
from .config import get_settings
from .converter import ConvertError, fetch_info
from .jobs import JobManager
from .urls import normalize_youtube_url

logging.basicConfig(level=logging.INFO)
STATIC = Path(__file__).parent / "static"
SWEEP_EVERY = 600
POT_URL = "http://127.0.0.1:4416/ping"


def _pot_alive() -> bool:
    try:
        with urllib.request.urlopen(POT_URL, timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


class LoginIn(BaseModel):
    code: str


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

    app = FastAPI(title="TuneGrab", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.jobs = JobManager(settings)

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "pot": _pot_alive()}

    @app.get("/api/session")
    def session(request: Request):
        return {"authed": is_authed(request)}

    @app.post("/api/login")
    async def login(body: LoginIn, request: Request, response: Response):
        if not check_code(body.code, settings):
            await asyncio.sleep(0.5)  # slow down guessing
            raise HTTPException(status_code=401, detail="Wrong access code.")
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, make_token(settings), max_age=MAX_AGE, httponly=True,
                            samesite="lax", secure=secure)
        return {"ok": True}

    @app.post("/api/info", dependencies=[Depends(require_auth)])
    async def info(body: InfoIn):
        url = _url(body.url)
        try:
            return await run_in_threadpool(fetch_info, url, settings)
        except ConvertError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/convert", dependencies=[Depends(require_auth)])
    def convert(body: ConvertIn):
        url = _url(body.url)
        try:
            return {"job_id": app.state.jobs.submit(url, body.format, body.quality)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/jobs/{job_id}", dependencies=[Depends(require_auth)])
    def job_status(job_id: str):
        job = app.state.jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="This file has expired. Convert it again.")
        return job.public()

    @app.get("/api/jobs/{job_id}/file", dependencies=[Depends(require_auth)])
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

