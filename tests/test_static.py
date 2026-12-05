from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_index_served(tmp_path):
    s = Settings(cookies_file=None, data_dir=tmp_path)
    with TestClient(create_app(s)) as c:
        r = c.get("/")
        assert r.status_code == 200 and 'id="url"' in r.text
        assert c.get("/manifest.webmanifest").status_code == 200
        assert c.get("/app.js").status_code == 200


def test_landing_sections_and_legal_pages(tmp_path):
    s = Settings(cookies_file=None, data_dir=tmp_path)
    with TestClient(create_app(s)) as c:
        html = c.get("/").text
        for anchor in ('id="how"', 'id="features"', 'id="faq"', 'id="about"', 'id="convertLabel"', 'id="confetti"'):
            assert anchor in html
        assert "Hasnain Maqsood" in html and "kaamai.ethiodeploy.app" in html
        for page in ("/privacy.html", "/terms.html", "/legal.css"):
            assert c.get(page).status_code == 200
        assert "deleted automatically after 1 hour" in c.get("/privacy.html").text
