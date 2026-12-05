"""YouTube URL validation and normalisation."""
import re
from urllib.parse import parse_qs, urlparse

_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_PATH_PREFIXES = ("/shorts/", "/embed/", "/live/", "/v/")


def normalize_youtube_url(url: str) -> str:
    """Return https://www.youtube.com/watch?v=<id> or raise ValueError("Not a YouTube link")."""
    raw = (url or "").strip()
    if raw and "://" not in raw:
        raw = "https://" + raw
    try:
        parsed = urlparse(raw)
    except ValueError:
        parsed = None
    video_id = None
    if parsed and parsed.scheme in ("http", "https"):
        host = (parsed.hostname or "").lower()
        if host == "youtu.be":
            video_id = parsed.path.lstrip("/").split("/")[0]
        elif host in _HOSTS:
            if parsed.path == "/watch":
                video_id = parse_qs(parsed.query).get("v", [None])[0]
            else:
                for prefix in _PATH_PREFIXES:
                    if parsed.path.startswith(prefix):
                        video_id = parsed.path[len(prefix):].split("/")[0]
                        break
    if not video_id or not _ID.match(video_id):
        raise ValueError("Not a YouTube link")
    return f"https://www.youtube.com/watch?v={video_id}"
