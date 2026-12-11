import re
from urllib.parse import unquote, urlsplit

from .bookmark_sources import SOURCES_BY_HOST, clip_identity, is_facebook_video, video_metadata_source
from .page_metadata import EMPTY_PAGE, clean
from .url_parser import URL_CANDIDATE

BLOCK_PAGE_TITLES = {
    "access denied",
    "just a moment...",
    "page not found",
    "robot check",
    "log in to facebook",
    "facebook – log in or sign up",
    "facebook - log in or sign up",
}
INDEX_PAGES = {"index", "default", "home"}
FILE_VIDEO = re.compile(r"\.(?:mp4|webm|ogv|ogg)$", re.IGNORECASE)
HASHTAG = re.compile(r"""(?<!\w)(?:[#＃]\w[^\s#＃()\[\]{}<>"“”‘’.,;:!?/\\|]*)+[.,;:!?]*""")
CAPTION_TITLE_LIMIT = 120
CAPTION_LINE_LIMIT = 3


def friendly_words(value):
    return " ".join(word[:1].upper() + word[1:] for word in re.split(r"[-_\s]+", value) if word)


def site_title(parts):
    host = parts.hostname or ""
    source = SOURCES_BY_HOST.get(host)
    if source:
        return source.name
    label = host.removeprefix("www.").split(".", 1)[0]
    try:
        label = label.encode("ascii").decode("idna")
    except (UnicodeError, ValueError):
        pass
    return friendly_words(label) or host


def path_title(path):
    final_part = unquote(path.rstrip("/").rsplit("/", 1)[-1])
    final_part = re.sub(r"\.(?:html?|php|aspx?|mp4|webm|ogv|ogg)$", "", final_part, flags=re.IGNORECASE)
    if final_part.casefold() in INDEX_PAGES or final_part.isdecimal():
        return ""
    if final_part.startswith("@"):
        return final_part
    return friendly_words(final_part)


def is_video(parts):
    return bool(
        video_metadata_source(parts)
        or FILE_VIDEO.search(parts.path)
        or is_facebook_video(parts)
        or clip_identity(parts.geturl())
    )


def facebook_page_caption(title, description):
    # The public page can wrap the full caption in engagement counts and an author name.
    _, _, remainder = title.partition(" | ")
    caption, _, _ = remainder.rpartition(" | ")
    excerpt = description.rstrip(".… ")
    return caption if excerpt and caption.startswith(excerpt) else ""


def caption_title(caption, *, bare_url=""):
    caption = URL_CANDIDATE.sub("", caption)
    if bare_url:
        bare_url = re.escape(bare_url.rstrip("/"))
        caption = re.sub(rf"(?<![\w@.]){bare_url}/?(?![\w/])", "", caption)
    lines = []
    for line in caption.splitlines():
        line = " ".join(HASHTAG.sub("", line).split()).strip(" -–—|:")
        if not line.strip("()[]{}.,;!? "):
            continue
        lines.append(line)
        if len(lines) == CAPTION_LINE_LIMIT:
            break
    title = "\n".join(lines)
    if len(title) <= CAPTION_TITLE_LIMIT:
        return title
    excerpt = title[: CAPTION_TITLE_LIMIT - 1]
    boundary = excerpt.rfind(" ", excerpt.rfind("\n") + 1)
    if boundary >= CAPTION_TITLE_LIMIT // 2 and not title[len(excerpt)].isspace():
        excerpt = excerpt[:boundary]
    return excerpt.rstrip() + "…"


def bookmark_title(url, page=EMPTY_PAGE, caption=""):
    message_title = caption_title(caption, bare_url=url.split("://", 1)[-1]) if caption else ""
    if message_title:
        return message_title

    parts = urlsplit(url)
    brand = site_title(parts)
    detail = path_title(parts.path)
    if brand == "YouTube" and parts.path.rstrip("/").casefold() == "/login":
        return "YouTube Login"

    video = is_video(parts)
    hostname = parts.hostname or ""
    generic = {
        brand.casefold(),
        hostname,
        hostname.removeprefix("www."),
        f"{brand} video player".casefold(),
        f"{brand} video".casefold(),
    }
    title = clean(page.title, 512)
    description = clean(page.description, 512)
    if video:
        if is_facebook_video(parts):
            title = facebook_page_caption(title, description) or title
        title = caption_title(title)
    if title and title.casefold() not in generic | BLOCK_PAGE_TITLES:
        return title
    if video:
        description = caption_title(description)
        if description and description.casefold() not in generic | BLOCK_PAGE_TITLES:
            return description
        if not FILE_VIDEO.search(parts.path):
            return f"{brand} Video"

    return clean(f"{brand} {detail}" if detail else brand, 512)


def has_placeholder_title(url, title):
    parts = urlsplit(url)
    hostname = parts.hostname or ""
    if title.casefold() in {hostname, hostname.removeprefix("www.")}:
        return True
    brand = site_title(parts)
    return is_video(parts) and title.casefold() in {brand.casefold(), f"{brand} video".casefold()}
