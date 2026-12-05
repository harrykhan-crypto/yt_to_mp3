"""In-memory conversion queue."""
import logging
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .converter import MP3_QUALITIES, MP4_HEIGHTS, ConvertError, convert

log = logging.getLogger("takeaudio.jobs")
FILE_TTL = 3600
MAX_PENDING = 20


@dataclass
class Job:
    id: str
    url: str
    fmt: str
    quality: int
    status: str = "queued"  # queued | working | done | error
    progress: int = 0
    error: str | None = None
    filename: str | None = None
    path: Path | None = None
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def public(self) -> dict:
        return {"id": self.id, "status": self.status, "progress": self.progress,
                "error": self.error, "filename": self.filename, "format": self.fmt}


class JobManager:
    def __init__(self, settings, workers: int = 2):
        self.settings = settings
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="convert")
        self.root = Path(settings.data_dir) / "jobs"
        self.root.mkdir(parents=True, exist_ok=True)

    def submit(self, url: str, fmt: str, quality: int) -> str:
        allowed = {"mp3": MP3_QUALITIES, "mp4": MP4_HEIGHTS}.get(fmt)
        if not allowed or quality not in allowed:
            raise ValueError("Unsupported format or quality")
        with self._lock:
            pending = sum(j.status in ("queued", "working") for j in self._jobs.values())
            if pending >= MAX_PENDING:
                raise RuntimeError("Server is busy. Try again in a minute.")
            job = Job(id=uuid.uuid4().hex, url=url, fmt=fmt, quality=quality)
            self._jobs[job.id] = job
        self._pool.submit(self._run, job)
        return job.id

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _run(self, job: Job) -> None:
        job.status = "working"
        out_dir = self.root / job.id
        out_dir.mkdir(parents=True, exist_ok=True)

        def progress(p: int) -> None:
            job.progress = max(job.progress, min(99, int(p)))

        try:
            job.path, job.filename = convert(job.url, job.fmt, job.quality, out_dir, self.settings, progress)
            job.progress = 100
            job.status = "done"
        except ConvertError as exc:
            job.error, job.status = str(exc), "error"
        except Exception:
            log.exception("conversion crashed for %s", job.url)
            job.error, job.status = "Conversion failed. Please try again.", "error"
        finally:
            job.finished_at = time.time()
            if job.status == "error":
                shutil.rmtree(out_dir, ignore_errors=True)

    def sweep(self, now: float | None = None) -> None:
        now = now or time.time()
        with self._lock:
            expired = [j for j in self._jobs.values() if j.finished_at and now - j.finished_at > FILE_TTL]
            for j in expired:
                del self._jobs[j.id]
        for j in expired:
            shutil.rmtree(self.root / j.id, ignore_errors=True)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
