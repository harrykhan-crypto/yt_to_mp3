from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_index_served(tmp_path):
    s = Settings(access_code="x", secret_key="k", cookies_file=None, data_dir=tmp_path)
    with TestClient(create_app(s)) as c:
        r = c.get("/")
        assert r.status_code == 200 and 'id="url"' in r.text
        assert c.get("/manifest.webmanifest").status_code == 200
        assert c.get("/app.js").status_code == 200
