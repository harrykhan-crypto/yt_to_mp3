"""Settings read from environment variables."""
import os
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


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
        path.write_text(cookies.replace("\\n", "\n") + "\n")
        path.chmod(0o600)
        cookies_file = str(path)
    return Settings(
        access_code=os.environ.get("ACCESS_CODE", ""),
        secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        cookies_file=cookies_file,
        data_dir=data_dir,
    )
