import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit


@dataclass(frozen=True)
class BookmarkSource:
    key: str
    name: str
    domains: tuple[str, ...]


SITES = (
    BookmarkSource(
        "tiktok.com",
        "TikTok",
        ("tiktok.com", "www.tiktok.com", "m.tiktok.com", "vm.tiktok.com", "vt.tiktok.com"),
    ),
    BookmarkSource(
        "youtube.com", "YouTube", ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be")
    ),
    BookmarkSource(
        "facebook.com",
        "Facebook",
        ("facebook.com", "www.facebook.com", "m.facebook.com", "web.facebook.com", "fb.watch"),
    ),
    BookmarkSource(
        "instagram.com", "Instagram", ("instagram.com", "www.instagram.com", "m.instagram.com")
    ),
)
SOURCES_BY_HOST = {domain: source for source in SITES for domain in source.domains}
SOURCES_BY_KEY = {source.key: source for source in SITES}
TRACKING_KEYS = {"fbclid", "gclid", "is_from_webapp", "mibextid", "sender_device", "si"}


def bookmark_source(domain):
    known = SOURCES_BY_HOST.get(domain)
    if known:
        return known
    root = domain.removeprefix("www.")
    if "." not in root or len(root) > 80:
        return None
    return BookmarkSource(root, root, (root, f"www.{root}"))


def library_source(domain):
    return bookmark_source(domain) or BookmarkSource(domain, domain, (domain,))


def library_source_domains(key):
    registered = SOURCES_BY_KEY.get(key)
    candidates = registered.domains if registered else (key, f"www.{key}")
    return tuple(domain for domain in candidates if library_source(domain).key == key)


def is_facebook_video(parts):
    path = parts.path.rstrip("/")
    if parts.hostname == "fb.watch":
        return bool(re.fullmatch(r"/[\w-]+", path))
    source = SOURCES_BY_HOST.get(parts.hostname)
    if not source or source.key != "facebook.com":
        return False
    if path in {"/watch", "/video.php", "/watch/live"}:
        return any(key == "v" for key, _ in parse_qsl(parts.query))
    return bool(
        re.fullmatch(
            r"/(?:(?:share/[vr]|reels?|watch)/[\w-]+|(?:[^/]+/)*videos/(?:[^/]+/)?[\w-]+)", path
        )
    )


def youtube_video_id(parts):
    host = parts.hostname
    source = SOURCES_BY_HOST.get(host)
    if not source or source.key != "youtube.com":
        return None
    path = parts.path.rstrip("/")
    if host == "youtu.be":
        video = path.strip("/")
    elif path == "/watch":
        video = next((value for key, value in parse_qsl(parts.query) if key == "v"), "")
    else:
        segments = path.strip("/").split("/")
        video = segments[1] if len(segments) == 2 and segments[0] in {"shorts", "embed", "live"} else ""
    return video if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) else None


def video_metadata_source(parts):
    video = youtube_video_id(parts)
    if video:
        return "https://www.youtube.com/oembed", f"https://www.youtube.com/watch?v={video}"
    host = parts.hostname
    source = SOURCES_BY_HOST.get(host)
    if source and source.key == "tiktok.com":
        path = parts.path.rstrip("/")
        if re.fullmatch(r"/@[A-Za-z0-9_.]+/video/[0-9]{8,24}", path):
            return "https://www.tiktok.com/oembed", f"https://www.tiktok.com{path}"
        if host in {"vm.tiktok.com", "vt.tiktok.com"} and re.fullmatch(r"/[A-Za-z0-9_-]+", path):
            return "https://www.tiktok.com/oembed", f"https://{host}{path}/"
    return None


VIDEO_FOLDERS = {"tiktok.com", "instagram.com"}


def clip_identity(url):
    parts = urlsplit(url)
    host = parts.hostname
    source = SOURCES_BY_HOST.get(host)
    if not source:
        return None
    path = parts.path.rstrip("/")
    if source.key == "tiktok.com":
        if match := re.fullmatch(r"/@[^/]+/video/([0-9]+)", path):
            return match[1]
        if match := re.fullmatch(r"/t/([\w-]+)", path):
            return "share/" + match[1]
        if host in {"vm.tiktok.com", "vt.tiktok.com"} and re.fullmatch(r"/[\w-]+", path):
            return "share" + path
    if source.key == "instagram.com":
        if match := re.fullmatch(r"/(?:[^/]+/)?(?:reels?|tv)/([\w-]+)", path):
            return match[1]
        if match := re.fullmatch(r"/share/reel/([\w-]+)", path):
            return "share/" + match[1]
    return None


def source_link_identity(url, source):
    """Ignore share tracking for the grouping threshold without rewriting a saved URL."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    path = parts.path
    if source.key == "youtube.com":
        video = youtube_video_id(parts)
        if video:
            return ("youtube-video", video)
    tracking_free = tuple(
        (key, value) for key, value in query if key not in TRACKING_KEYS and not key.startswith("utm_")
    )
    return (parts.port, path, tracking_free, parts.fragment)
