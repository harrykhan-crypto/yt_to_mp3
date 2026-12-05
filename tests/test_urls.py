import pytest
from app.urls import normalize_youtube_url

CANON = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

@pytest.mark.parametrize("url", [
    "https://youtu.be/dQw4w9WgXcQ",
    "https://youtu.be/dQw4w9WgXcQ?si=abc",
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123&index=2",
    "https://youtube.com/shorts/dQw4w9WgXcQ",
    "https://music.youtube.com/watch?v=dQw4w9WgXcQ&feature=share",
    "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
    "  youtube.com/watch?v=dQw4w9WgXcQ  ",
    "https://www.youtube.com/embed/dQw4w9WgXcQ",
    "https://www.youtube.com/live/dQw4w9WgXcQ",
])
def test_valid_urls_normalize(url):
    assert normalize_youtube_url(url) == CANON

@pytest.mark.parametrize("url", [
    "https://evil.com/watch?v=dQw4w9WgXcQ",
    "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",
    "hello",
    "",
    "https://www.youtube.com/playlist?list=PL123",
    "https://www.youtube.com/watch?v=short",
    "javascript:alert(1)",
])
def test_invalid_urls_raise(url):
    with pytest.raises(ValueError, match="Not a YouTube link"):
        normalize_youtube_url(url)
