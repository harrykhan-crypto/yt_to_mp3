"""Thin wrapper around yt-dlp + ffmpeg."""
import copy
import re
import threading
import time
from pathlib import Path
from typing import Callable

from yt_dlp import YoutubeDL

MP3_QUALITIES = (128, 192, 320)
MP4_HEIGHTS = (360, 720, 1080)
MAX_DURATION = {"mp3": 7200, "mp4": 3600}


class ConvertError(Exception):
    """Error whose message is safe to show to the user."""


# The preview lookup (/api/info) already does the slow part of talking to YouTube:
# page, player JS challenge (deno) and PO token. Keep that result for a few minutes so
# the Convert click can start downloading right away instead of asking YouTube again.
INFO_TTL = 600
INFO_CACHE_MAX = 30
_info_cache: dict[str, tuple[float, dict]] = {}
_info_lock = threading.Lock()


def _cache_put(url: str, info: dict) -> None:
    with _info_lock:
        _info_cache[url] = (time.monotonic(), info)
        while len(_info_cache) > INFO_CACHE_MAX:
            _info_cache.pop(next(iter(_info_cache)))


def _cache_get(url: str) -> dict | None:
    with _info_lock:
        hit = _info_cache.get(url)
        if not hit:
            return None
        if time.monotonic() - hit[0] > INFO_TTL:
            _info_cache.pop(url, None)
            return None
        return copy.deepcopy(hit[1])


def _cache_drop(url: str) -> None:
    with _info_lock:
        _info_cache.pop(url, None)


def clear_info_cache() -> None:
    with _info_lock:
        _info_cache.clear()


def _base_opts(settings) -> dict:
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "noprogress": True,
            "socket_timeout": 30, "retries": 3}
    if settings.cookies_file:
        opts["cookiefile"] = settings.cookies_file
    return opts


def build_opts(fmt: str, quality: int, out_dir: Path, settings, progress_hook) -> dict:
    opts = _base_opts(settings)
    opts["outtmpl"] = {"default": str(Path(out_dir) / "media.%(ext)s"),
                       "thumbnail": str(Path(out_dir) / "media.%(ext)s")}
    opts["progress_hooks"] = [progress_hook]
    if fmt == "mp3":
        if quality not in MP3_QUALITIES:
            raise ValueError("Unsupported MP3 quality")
        opts["format"] = "bestaudio/best"
        opts["writethumbnail"] = True
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": str(quality)},
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail"},
        ]
    elif fmt == "mp4":
        if quality not in MP4_HEIGHTS:
            raise ValueError("Unsupported MP4 quality")
        h = quality
        opts["format"] = (f"bv*[height<={h}][vcodec^=avc1]+ba[ext=m4a]/"
                          f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b")
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [{"key": "FFmpegMetadata", "add_metadata": True}]
    else:
        raise ValueError("Unsupported format")
    return opts


def _artist(info: dict) -> str | None:
    artist = info.get("artist") or info.get("creator") or info.get("uploader") or info.get("channel")
    if artist and artist.endswith(" - Topic"):
        artist = artist[: -len(" - Topic")]
    return artist


def safe_filename(title: str, artist: str | None, ext: str) -> str:
    def clean(s: str) -> str:
        s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", s or "")
        return re.sub(r"\s+", " ", s).strip(" .")
    title, artist = clean(title), clean(artist or "")
    if artist and artist.lower() not in title.lower():
        title = f"{artist} - {title}" if title else artist
    title = title[:150].strip(" .")
    return f"{title or ('audio' if ext == 'mp3' else 'video')}.{ext}"


def friendly_error(msg: str) -> str:
    m = (msg or "").lower()
    if "confirm your age" in m or "age-restricted" in m or "inappropriate for some users" in m:
        return "Age-restricted video. The server needs YouTube cookies (YT_COOKIES) for this one."
    if "not a bot" in m or "429" in m or "too many requests" in m:
        return "YouTube blocked the server for now. Try again in a few minutes, or add YT_COOKIES."
    if "private video" in m:
        return "This video is private."
    if "video unavailable" in m or "not available" in m or "removed" in m:
        return "This video is unavailable."
    return "Conversion failed. Please try again."


def _check(info: dict, fmt: str) -> None:
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise ConvertError("Live streams can't be converted.")
    duration = info.get("duration") or 0
    if duration > MAX_DURATION[fmt]:
        limit = MAX_DURATION[fmt] // 3600
        raise ConvertError(f"Video is too long (max {limit} hour{'s' if limit > 1 else ''} for {fmt.upper()}).")


def fetch_info(url: str, settings) -> dict:
    try:
        with YoutubeDL(_base_opts(settings)) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # yt-dlp raises DownloadError/ExtractorError
        raise ConvertError(friendly_error(str(exc))) from exc
    _cache_put(url, info)
    max_h = max((f.get("height") or 0 for f in info.get("formats") or []
                 if f.get("vcodec") not in (None, "none")), default=0)
    heights = [h for h in MP4_HEIGHTS if h <= max_h] or [MP4_HEIGHTS[0]]
    return {"id": info.get("id"), "title": info.get("title") or "", "artist": _artist(info),
            "duration": info.get("duration"), "thumbnail": info.get("thumbnail"), "heights": heights}


def convert(url: str, fmt: str, quality: int, out_dir: Path, settings,
            on_progress: Callable[[int], None]) -> tuple[Path, str]:
    """Download + convert into out_dir. Returns (file path, download filename)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    streams = {"n": 0, "last": None}
    parts = 2 if fmt == "mp4" else 1

    def hook(d):
        if d.get("filename") != streams["last"]:
            streams["last"] = d.get("filename")
            streams["n"] = min(streams["n"] + 1, parts)
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            frac = (d.get("downloaded_bytes") or 0) / total if total else 0
            done = (streams["n"] - 1 + min(frac, 1)) / parts
            on_progress(max(1, min(90, int(done * 90))))
        elif d.get("status") == "finished":
            on_progress(min(90, int(streams["n"] / parts * 90)))

    opts = build_opts(fmt, quality, out_dir, settings, hook)
    cached = _cache_get(url)
    _cache_drop(url)  # use a preview result at most once
    try:
        with YoutubeDL(opts) as ydl:
            info = None
            if cached is not None:
                _check(cached, fmt)
                try:
                    ydl.process_ie_result(cached, download=True)
                    info = cached
                except Exception:
                    # Stream links in the preview may have gone stale: clean up and look it up fresh.
                    for leftover in out_dir.iterdir():
                        leftover.unlink(missing_ok=True)
                    streams.update(n=0, last=None)
            if info is None:
                info = ydl.extract_info(url, download=False)
                _check(info, fmt)
                ydl.process_ie_result(info, download=True)
    except ConvertError:
        raise
    except Exception as exc:
        raise ConvertError(friendly_error(str(exc))) from exc
    on_progress(95)
    files = [p for p in out_dir.glob(f"media.{fmt}")]
    if not files:
        raise ConvertError("Conversion failed. Please try again.")
    for leftover in out_dir.iterdir():
        if leftover != files[0]:
            leftover.unlink(missing_ok=True)
    return files[0], safe_filename(info.get("title") or "", _artist(info), fmt)
