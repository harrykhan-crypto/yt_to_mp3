from pathlib import Path

import pytest

from app import converter
from app.config import Settings


def settings(tmp_path, cookies=None):
    return Settings(cookies_file=cookies, data_dir=tmp_path)


def pp_keys(opts):
    return [p["key"] for p in opts["postprocessors"]]


def test_mp3_opts(tmp_path):
    opts = converter.build_opts("mp3", 192, tmp_path, settings(tmp_path), lambda d: None)
    extract = next(p for p in opts["postprocessors"] if p["key"] == "FFmpegExtractAudio")
    assert extract["preferredcodec"] == "mp3"
    assert extract["preferredquality"] == "192"
    assert "FFmpegMetadata" in pp_keys(opts)
    assert "EmbedThumbnail" in pp_keys(opts)
    assert opts["writethumbnail"] is True
    assert opts["noplaylist"] is True
    assert "cookiefile" not in opts


def test_mp4_opts(tmp_path):
    opts = converter.build_opts("mp4", 720, tmp_path, settings(tmp_path, "/c.txt"), lambda d: None)
    assert "height<=720" in opts["format"]
    assert opts["merge_output_format"] == "mp4"
    assert opts["noplaylist"] is True
    assert opts["cookiefile"] == "/c.txt"


@pytest.mark.parametrize("fmt,q", [("mp3", 256), ("mp4", 480), ("flac", 192)])
def test_bad_quality_or_format(tmp_path, fmt, q):
    with pytest.raises(ValueError):
        converter.build_opts(fmt, q, tmp_path, settings(tmp_path), lambda d: None)


def test_safe_filename():
    name = converter.safe_filename('AC/DC: "Hi" 🎵 <x>?', "Band", "mp3")
    for ch in '/\\:"<>?*|':
        assert ch not in name
    assert name.endswith(".mp3")
    assert "Band" in name and "🎵" in name


def test_safe_filename_skips_artist_already_in_title():
    assert converter.safe_filename("Band - Song", "Band", "mp3") == "Band - Song.mp3"


def test_safe_filename_empty():
    assert converter.safe_filename("///", None, "mp4") == "video.mp4"


@pytest.mark.parametrize("msg,expect", [
    ("ERROR: [youtube] x: Sign in to confirm you’re not a bot", "blocked"),
    ("ERROR: HTTP Error 429: Too Many Requests", "blocked"),
    ("ERROR: Sign in to confirm your age", "Age-restricted"),
    ("ERROR: Private video", "private"),
    ("ERROR: Video unavailable", "unavailable"),
    ("something weird", "try again"),
])
def test_friendly_error(msg, expect):
    assert expect.lower() in converter.friendly_error(msg).lower()


class FakeYDL:
    info = {"id": "abc", "title": "Song", "uploader": "Chan", "duration": 200,
            "thumbnail": "http://t/x.jpg", "formats": [{"height": 1080, "vcodec": "avc1"},
                                                     {"height": None, "vcodec": "none"}]}

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        return dict(self.info)

    def process_ie_result(self, info, download=True):
        for hook in self.opts.get("progress_hooks", []):
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
        out = Path(self.opts["outtmpl"]["default"].replace("%(ext)s", "mp3"))
        out.write_bytes(b"ID3data")
        return info


def test_fetch_info(monkeypatch, tmp_path):
    monkeypatch.setattr(converter, "YoutubeDL", FakeYDL)
    info = converter.fetch_info("https://www.youtube.com/watch?v=abcdefghijk", settings(tmp_path))
    assert info == {"id": "abc", "title": "Song", "artist": "Chan", "duration": 200,
                    "thumbnail": "http://t/x.jpg", "heights": [360, 720, 1080]}


def test_convert_reports_progress_and_returns_file(monkeypatch, tmp_path):
    monkeypatch.setattr(converter, "YoutubeDL", FakeYDL)
    seen = []
    path, filename = converter.convert("https://www.youtube.com/watch?v=abcdefghijk", "mp3", 192,
                                       tmp_path, settings(tmp_path), seen.append)
    assert path.exists() and path.suffix == ".mp3"
    assert filename == "Chan - Song.mp3"
    assert seen and 0 < seen[0] < 100


def test_convert_rejects_too_long(monkeypatch, tmp_path):
    class Long(FakeYDL):
        info = {**FakeYDL.info, "duration": 3601}
    monkeypatch.setattr(converter, "YoutubeDL", Long)
    with pytest.raises(converter.ConvertError, match="too long"):
        converter.convert("u", "mp4", 720, tmp_path, settings(tmp_path), lambda p: None)


def test_convert_rejects_live(monkeypatch, tmp_path):
    class Live(FakeYDL):
        info = {**FakeYDL.info, "is_live": True, "duration": None}
    monkeypatch.setattr(converter, "YoutubeDL", Live)
    with pytest.raises(converter.ConvertError, match="Live"):
        converter.convert("u", "mp3", 192, tmp_path, settings(tmp_path), lambda p: None)


@pytest.fixture(autouse=True)
def _empty_info_cache():
    converter.clear_info_cache()
    yield
    converter.clear_info_cache()


class CountingYDL(FakeYDL):
    extracts = 0
    fail_downloads = 0

    def extract_info(self, url, download=False):
        type(self).extracts += 1
        return dict(self.info)

    def process_ie_result(self, info, download=True):
        if type(self).fail_downloads:
            type(self).fail_downloads -= 1
            raise RuntimeError("HTTP Error 403: Forbidden")
        return super().process_ie_result(info, download)


URL = "https://www.youtube.com/watch?v=abcdefghijk"


def test_convert_reuses_info_from_preview(monkeypatch, tmp_path):
    class Y(CountingYDL):
        extracts = 0
    monkeypatch.setattr(converter, "YoutubeDL", Y)
    converter.fetch_info(URL, settings(tmp_path))
    converter.convert(URL, "mp3", 192, tmp_path, settings(tmp_path), lambda p: None)
    assert Y.extracts == 1  # YouTube is asked once, not twice


def test_cached_info_expires(monkeypatch, tmp_path):
    class Y(CountingYDL):
        extracts = 0
    monkeypatch.setattr(converter, "YoutubeDL", Y)
    clock = [1000.0]
    monkeypatch.setattr(converter.time, "monotonic", lambda: clock[0])
    converter.fetch_info(URL, settings(tmp_path))
    clock[0] += converter.INFO_TTL + 1
    converter.convert(URL, "mp3", 192, tmp_path, settings(tmp_path), lambda p: None)
    assert Y.extracts == 2


def test_stale_cached_info_falls_back_to_fresh_lookup(monkeypatch, tmp_path):
    class Y(CountingYDL):
        extracts = 0
        fail_downloads = 1
    monkeypatch.setattr(converter, "YoutubeDL", Y)
    converter.fetch_info(URL, settings(tmp_path))
    path, _ = converter.convert(URL, "mp3", 192, tmp_path, settings(tmp_path), lambda p: None)
    assert path.exists() and Y.extracts == 2
