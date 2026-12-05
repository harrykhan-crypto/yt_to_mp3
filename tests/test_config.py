import base64

from app import config

NETSCAPE = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc\n.youtube.com\tTRUE\t/\tTRUE\t0\tHSID\tdef\n"


def load(monkeypatch, tmp_path, value):
    config.get_settings.cache_clear()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("YT_COOKIES", value)
    s = config.get_settings()
    config.get_settings.cache_clear()
    return open(s.cookies_file).read() if s.cookies_file else None


def test_plain_cookies(monkeypatch, tmp_path):
    assert ".youtube.com\tTRUE" in load(monkeypatch, tmp_path, NETSCAPE)


def test_escaped_newlines(monkeypatch, tmp_path):
    text = load(monkeypatch, tmp_path, NETSCAPE.replace("\n", "\\n"))
    assert text.count("\n") >= 3


def test_base64_cookies(monkeypatch, tmp_path):
    text = load(monkeypatch, tmp_path, base64.b64encode(NETSCAPE.encode()).decode())
    assert "HSID\tdef" in text


def test_count_youtube_cookies():
    assert config.count_youtube_cookies(NETSCAPE) == 2
