"""Validate YouTube lesson links before exposing them to either client."""
import re
from urllib.parse import parse_qs, urlsplit

_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com",
          "youtu.be", "www.youtu.be", "www.youtube-nocookie.com"}


def youtube_video_id(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return None
    if (parsed.scheme != "https" or parsed.hostname not in _HOSTS or parsed.username
            or parsed.password or port not in (None, 443)):
        return None
    if parsed.hostname in {"youtu.be", "www.youtu.be"}:
        candidate = parsed.path.removeprefix("/") if parsed.path.count("/") == 1 else ""
    elif parsed.path == "/watch":
        candidates = parse_qs(parsed.query).get("v", [])
        candidate = candidates[0] if len(candidates) == 1 else ""
    elif parsed.path.startswith("/embed/") or parsed.path.startswith("/shorts/"):
        candidate = parsed.path.rsplit("/", 1)[-1] if parsed.path.count("/") == 2 else ""
    else:
        candidate = ""
    return candidate if _VIDEO_ID.fullmatch(candidate) else None
