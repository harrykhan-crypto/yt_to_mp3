"""Settings read from environment variables."""
import os
import base64
import binascii
import hashlib
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


log = logging.getLogger("tunegrab.config")


def _decode_cookies(raw: str) -> str:
    """Accept cookies.txt as plain text, with literal \\n escapes, or base64."""
    raw = raw.strip()
    if "\t" not in raw and "\\t" not in raw:
        try:
            raw = base64.b64decode(raw, validate=False).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            pass
    return raw.replace("\\n", "\n").replace("\\t", "\t").replace("\r\n", "\n")


def count_youtube_cookies(text: str) -> int:
    return sum(1 for line in text.splitlines()
               if "youtube.com\t" in line and not line.startswith("# "))


@dataclass(frozen=True)
class Settings:
    access_code: str
    secret_key: str
    cookies_file: str | None
    data_dir: Path


@lru_cache
def get_settings() -> Settings:
    data_dir = Path(os.environ.get("DATA_DIR", "/tmp/tunegrab"))
    data_dir.mkdir(parents=True, exist_ok=True)
    cookies_file = None
    cookies = os.environ.get("YT_COOKIES", "").strip()
    if cookies:
        path = data_dir / "cookies.txt"
        text = _decode_cookies(cookies)
        path.write_text(text + "\n")
        log.info("YT_COOKIES loaded: %d youtube.com cookies", count_youtube_cookies(text))
        path.chmod(0o600)
        cookies_file = str(path)
    access_code = os.environ.get("ACCESS_CODE", "")
    # Stable default so logins survive machine restarts; changing ACCESS_CODE logs everyone out.
    default_key = hashlib.sha256(f"tunegrab:{access_code}".encode()).hexdigest()
    return Settings(
        access_code=access_code,
        secret_key=os.environ.get("SECRET_KEY") or default_key,
        cookies_file=cookies_file,
        data_dir=data_dir,
    )
