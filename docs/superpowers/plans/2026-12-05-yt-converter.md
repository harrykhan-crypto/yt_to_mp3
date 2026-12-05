# YouTube → MP3/MP4 Converter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Private, mobile-first YouTube → MP3/MP4 converter deployable to Fly.io via ethiodeploy.

**Architecture:** FastAPI app (`app/`) wrapping yt-dlp + ffmpeg, with an in-memory job queue (2 workers) and a static single-page frontend in `app/static/`. Packaged with a Dockerfile + fly.toml.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, yt-dlp, ffmpeg, itsdangerous, pytest + httpx.

**Spec:** `docs/superpowers/specs/2026-12-05-yt-converter-design.md`

## Global Constraints

- MP3 qualities: `128`, `192`, `320` (default `192`). MP4 heights: `360`, `720`, `1080` (default `720`).
- Max duration: MP3 7200 s, MP4 3600 s.
- Concurrency: 2 conversions; files deleted 3600 s after finishing; sweep every 600 s.
- Env: `ACCESS_CODE` (required), `SECRET_KEY`, optional `YT_COOKIES`, `DATA_DIR` (default `/tmp/tunegrab`).
- Auth cookie `tg_auth`, 30 days, HTTP-only, signed.
- Allowed hosts: youtube.com, www.youtube.com, m.youtube.com, music.youtube.com, youtu.be (incl. /shorts/).
- Theme: Sunset Warm tokens from the spec; DM Sans; radius 22px.
- Fly: internal port 8080, 512MB, auto stop/start, `/healthz` check.

## Review Focus

- Playlist URL (`watch?v=X&list=Y`) → converts only video X (`noplaylist=True`); test in Task 1.
- Non-YouTube or junk URL → 400 "Not a YouTube link" before calling yt-dlp; test in Task 1.
- YouTube bot-block error text ("Sign in to confirm") → friendly "YouTube blocked the server" message; test in Task 2.
- Download of a job that is not done / expired / unknown → 404/409, never a crash; test in Task 3.
- Filenames with `/`, `:`, quotes, emoji → safe on disk and in Content-Disposition; test in Task 2.

---

### Task 1: URL validation + config

**Files:** Create `app/__init__.py`, `app/config.py`, `app/urls.py`, `tests/test_urls.py`, `requirements.txt`, `requirements-dev.txt`

**Interfaces — Produces:**
- `app.config.Settings` (dataclass) with `access_code, secret_key, cookies_file: str|None, data_dir: Path`; `get_settings() -> Settings` (cached; writes `YT_COOKIES` to `data_dir/cookies.txt`).
- `app.urls.normalize_youtube_url(url: str) -> str` → `https://www.youtube.com/watch?v=<id>`; raises `ValueError("Not a YouTube link")`.

- [ ] Tests: `youtu.be/ID`, `watch?v=ID&list=L`, `shorts/ID`, `music.youtube.com/watch?v=ID` all → canonical; `https://evil.com/watch?v=x`, `hello`, `` raise ValueError.
- [ ] Implement, run `pytest tests/test_urls.py -v` → PASS. Commit.

### Task 2: Converter (yt-dlp wrapper)

**Files:** Create `app/converter.py`, `tests/test_converter.py`

**Interfaces — Produces:**
- `class ConvertError(Exception)` with user-facing message.
- `fetch_info(url: str, settings) -> dict` → `{id, title, artist, duration, thumbnail, heights: list[int]}`.
- `build_opts(fmt: str, quality: int, out_dir: Path, settings, progress_hook) -> dict` (yt-dlp options).
- `convert(url, fmt, quality, out_dir, settings, on_progress: Callable[[int], None]) -> Path`.
- `safe_filename(title: str, artist: str|None, ext: str) -> str`.
- `friendly_error(msg: str) -> str`.

- [ ] Tests: `build_opts("mp3",192,...)` has FFmpegExtractAudio with `preferredquality="192"`, FFmpegMetadata, EmbedThumbnail, `noplaylist=True`; `build_opts("mp4",720,...)` format string contains `height<=720` and `merge_output_format="mp4"`; cookies passed when set; `safe_filename('AC/DC: "Hi" 🎵', "Band", "mp3")` has no `/ : "` ; `friendly_error("Sign in to confirm you're not a bot")` mentions blocked; quality outside allowed → ValueError; duration over limit → ConvertError.
- [ ] Implement, run tests → PASS. Commit.

### Task 3: Jobs + API + auth

**Files:** Create `app/jobs.py`, `app/auth.py`, `app/main.py`, `tests/test_api.py`

**Interfaces:**
- Consumes Tasks 1–2.
- Produces `JobManager(settings, workers=2)` with `submit(url, fmt, quality) -> str`, `get(job_id) -> Job|None`, `sweep()`; `Job` fields `id, status, progress, error, filename, path, finished_at`.
- Routes per spec table.

- [ ] Tests (converter mocked via monkeypatch): `/api/info` without cookie → 401; login wrong code → 401, right → sets `tg_auth`; convert → job_id, poll until `done`, download returns bytes with `attachment; filename*=UTF-8''...`; unknown job → 404; file of non-done job → 409; expired job after `sweep()` → 404; `/healthz` → 200.
- [ ] Implement (ThreadPoolExecutor, lock-protected dict; background sweep task in lifespan), run tests → PASS. Commit.

### Task 4: Frontend (Sunset Warm)

**Files:** Create `app/static/index.html`, `app/static/style.css`, `app/static/app.js`; Modify `app/main.py` to serve `/` and `/static`.

- [ ] Screens: access code, main (link + Paste, MP3/MP4 toggle, quality chips swap per format, Convert, result card with thumbnail/progress/Download, error banner), history sheet (last 10 in localStorage).
- [ ] Test: `GET /` → 200 HTML containing `id="url"`. Manual Playwright screenshot at 390px with API mocked.
- [ ] Commit.

### Task 5: Docker + Fly + README

**Files:** Create `Dockerfile`, `.dockerignore`, `fly.toml`, `README.md`

- [ ] Dockerfile: `python:3.12-slim`, apt `ffmpeg`, pip install requirements, non-root, `uvicorn app.main:app --host 0.0.0.0 --port 8080`.
- [ ] fly.toml: per Global Constraints.
- [ ] README (Roman Urdu + English): deploy via ethiodeploy, set secrets, cookies how-to, "if it stops working → bump yt-dlp".
- [ ] Verify: `docker build` if available, else full pytest + local uvicorn smoke run. Commit and push.
