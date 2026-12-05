import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import converter, jobs
from app.config import Settings
from app.main import create_app

URL = "https://youtu.be/dQw4w9WgXcQ"


@pytest.fixture
def settings(tmp_path):
    return Settings(cookies_file=None, data_dir=tmp_path)


@pytest.fixture
def fake_convert(monkeypatch):
    calls = {}

    def convert(url, fmt, quality, out_dir, settings, on_progress):
        calls["url"] = url
        on_progress(50)
        p = Path(out_dir) / f"media.{fmt}"
        p.write_bytes(b"FAKE")
        return p, f"Chan - Söng.{fmt}"

    def fetch_info(url, settings):
        return {"id": "dQw4w9WgXcQ", "title": "Söng", "artist": "Chan", "duration": 200,
                "thumbnail": "http://t", "heights": [360, 720]}

    monkeypatch.setattr(jobs, "convert", convert)
    monkeypatch.setattr("app.main.fetch_info", fetch_info)
    return calls


@pytest.fixture
def client(settings, fake_convert):
    with TestClient(create_app(settings)) as c:
        yield c



def wait_done(c, job_id):
    for _ in range(100):
        j = c.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.02)
    raise AssertionError("job never finished")


def test_healthz(client):
    assert client.get("/healthz").status_code == 200






def test_info(client):
    r = client.post("/api/info", json={"url": URL})
    assert r.status_code == 200
    assert r.json()["title"] == "Söng"


def test_info_bad_url(client):
    r = client.post("/api/info", json={"url": "https://evil.com/x"})
    assert r.status_code == 400
    assert r.json()["detail"] == "Not a YouTube link"


def test_convert_and_download(client, fake_convert):
    r = client.post("/api/convert", json={"url": URL + "?list=PL1", "format": "mp3", "quality": 192})
    assert r.status_code == 200
    job = wait_done(client, r.json()["job_id"])
    assert job["status"] == "done" and job["progress"] == 100
    assert job["filename"] == "Chan - Söng.mp3"
    assert fake_convert["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    f = client.get(f"/api/jobs/{job['id']}/file")
    assert f.status_code == 200 and f.content == b"FAKE"
    assert "attachment" in f.headers["content-disposition"]
    assert "filename*=utf-8''" in f.headers["content-disposition"].lower()


def test_convert_bad_quality(client):
    r = client.post("/api/convert", json={"url": URL, "format": "mp3", "quality": 999})
    assert r.status_code == 400


def test_convert_error_message(client, monkeypatch):
    def boom(*a, **k):
        raise converter.ConvertError("This video is private.")
    monkeypatch.setattr(jobs, "convert", boom)
    jid = client.post("/api/convert", json={"url": URL, "format": "mp3", "quality": 192}).json()["job_id"]
    job = wait_done(client, jid)
    assert job["status"] == "error" and job["error"] == "This video is private."
    assert client.get(f"/api/jobs/{jid}/file").status_code == 409


def test_unexpected_crash_is_generic(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("internal path /secret")
    monkeypatch.setattr(jobs, "convert", boom)
    jid = client.post("/api/convert", json={"url": URL, "format": "mp4", "quality": 720}).json()["job_id"]
    job = wait_done(client, jid)
    assert job["status"] == "error" and "secret" not in job["error"]


def test_unknown_job(client):
    assert client.get("/api/jobs/nope").status_code == 404
    assert client.get("/api/jobs/nope/file").status_code == 404


def test_sweep_expires_jobs(settings, fake_convert):
    app = create_app(settings)
    with TestClient(app) as c:
        jid = c.post("/api/convert", json={"url": URL, "format": "mp3", "quality": 192}).json()["job_id"]
        job = wait_done(c, jid)
        path = app.state.jobs.get(jid).path
        assert path.exists()
        app.state.jobs.sweep(now=time.time() + 3601)
        assert c.get(f"/api/jobs/{jid}").status_code == 404
        assert not path.exists()



def test_healthz_reports_pot_status(client, monkeypatch):
    monkeypatch.setattr("app.main.POT_URL", "http://127.0.0.1:9/ping")
    body = client.get("/healthz").json()
    assert body == {"ok": True, "pot": False}


def test_open_without_login(client):
    assert client.post("/api/info", json={"url": URL}).status_code == 200


def test_rate_limit_per_ip(settings, fake_convert, monkeypatch):
    monkeypatch.setattr("app.main.CONVERT_LIMIT", 2)
    with TestClient(create_app(settings)) as c:
        h = {"Fly-Client-IP": "1.2.3.4"}
        body = {"url": URL, "format": "mp3", "quality": 192}
        assert c.post("/api/convert", json=body, headers=h).status_code == 200
        assert c.post("/api/convert", json=body, headers=h).status_code == 200
        r = c.post("/api/convert", json=body, headers=h)
        assert r.status_code == 429
        assert "limit" in r.json()["detail"].lower()
        assert c.post("/api/convert", json=body, headers={"Fly-Client-IP": "5.6.7.8"}).status_code == 200


def test_rate_limiter_window():
    from app.ratelimit import RateLimiter
    rl = RateLimiter(limit=2, window=3600)
    assert rl.hit("a", now=0) is None
    assert rl.hit("a", now=10) is None
    wait = rl.hit("a", now=20)
    assert wait == 3580
    assert rl.hit("a", now=3601) is None


def test_one_conversion_at_a_time_to_fit_in_memory(tmp_path):
    from app.jobs import JobManager
    m = JobManager(Settings(cookies_file=None, data_dir=tmp_path))
    try:
        assert m._pool._max_workers == 1
    finally:
        m.shutdown()
