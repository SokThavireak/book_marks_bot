"""Extract YouTube title, description, captions/transcript, detect language, and summarize in English."""

import json
import os
import re
from dataclasses import dataclass
from html import unescape
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .bookmark_sources import youtube_video_id
from .page_metadata import PageMetadata
from .translate import detect_and_translate

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


@dataclass(frozen=True)
class YouTubeAnalysis:
    signals: PageMetadata
    caption: str
    language: str = ""
    summary: str = ""


def _extract_player_response(html: str) -> dict:
    marker = "ytInitialPlayerResponse"
    idx = html.find(marker)
    if idx == -1:
        return {}
    start = html.find("{", idx)
    if start == -1:
        return {}
    decoder = json.JSONDecoder()
    try:
        data, _ = decoder.raw_decode(html, start)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _fetch_caption_text(base_url: str, *, limit: int = 1200) -> str:
    req = Request(base_url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=2.5) as response:
            if response.status != 200:
                return ""
            raw = response.read(256 * 1024).decode("utf-8", errors="replace")
    except (OSError, URLError, ValueError, TimeoutError):
        return ""
    if not raw.strip():
        return ""
    try:
        root = ElementTree.fromstring(raw)
        chunks = [unescape("".join(node.itertext())).strip() for node in root.findall(".//text")]
    except ElementTree.ParseError:
        chunks = [unescape(m) for m in re.findall(r"<text[^>]*>(.*?)</text>", raw, flags=re.DOTALL)]
    transcript = " ".join(" ".join(chunks).split())
    return transcript[:limit]


def fetch_youtube_details(url: str) -> tuple[str, str, str, str]:
    """Return (title, description, transcript, caption_lang) from a YouTube watch page."""
    vid = youtube_video_id(urlsplit(url))
    if not vid or os.getenv("BOOKMARK_DISABLE_TRANSLATE", "").lower() in {"1", "true", "yes"}:
        return "", "", "", ""
    req = Request(
        f"https://www.youtube.com/watch?v={vid}",
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    )
    try:
        with urlopen(req, timeout=3.0) as response:
            if response.status != 200:
                return "", "", "", ""
            html = response.read(1536 * 1024).decode("utf-8", errors="replace")
    except (OSError, URLError, ValueError, TimeoutError):
        return "", "", "", ""
    player = _extract_player_response(html)
    details = player.get("videoDetails") if isinstance(player.get("videoDetails"), dict) else {}
    title = " ".join((details.get("title") or "").split())[:512]
    description = " ".join((details.get("shortDescription") or "").split())[:1000]
    tracks = (
        player.get("captions", {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    )
    transcript = ""
    caption_lang = ""
    if isinstance(tracks, list) and tracks:
        # Prefer manual captions over auto-generated ASR tracks.
        chosen = next((t for t in tracks if isinstance(t, dict) and t.get("kind") != "asr"), tracks[0])
        if isinstance(chosen, dict) and isinstance(chosen.get("baseUrl"), str):
            caption_lang = str(chosen.get("languageCode") or "")
            transcript = _fetch_caption_text(chosen["baseUrl"])
    return title, description, transcript, caption_lang


def _concise_summary(title_en: str, desc_en: str, transcript_en: str) -> str:
    body = transcript_en or desc_en
    # Strip URLs and collapse whitespace for a readable 1-2 sentence summary.
    body = re.sub(r"https?://\S+", "", body).strip()
    body = " ".join(body.split())
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if len(s.strip()) >= 15]
    snippet = " ".join(sentences[:2])[:320] if sentences else body[:280]
    if title_en and snippet and title_en.casefold() not in snippet.casefold():
        return f"{title_en}. {snippet}"[:420]
    return (snippet or title_en)[:420]


def analyze_youtube(url: str, page: PageMetadata, caption: str) -> YouTubeAnalysis:
    """Run Steps 1-5 for a YouTube video: detect language, extract details/transcript, translate & summarize."""
    yt_title, yt_desc, transcript, caption_lang = fetch_youtube_details(url)
    title = page.title or yt_title
    description = page.description or yt_desc
    headings = " ".join(filter(None, (page.headings, transcript)))

    title_en, lang_t = detect_and_translate(title)
    desc_en, lang_d = detect_and_translate(description[:600]) if description else ("", "")
    transcript_en, lang_tr = detect_and_translate(transcript[:900]) if transcript else ("", "")
    caption_en, lang_c = detect_and_translate(caption) if caption else ("", "")

    detected_lang = lang_t or caption_lang or lang_d or lang_tr or lang_c or ""
    signals = PageMetadata(
        title=f"{title} {title_en}".strip() if title_en else title,
        description=f"{description} {desc_en}".strip() if desc_en else description,
        headings=f"{headings} {transcript_en}".strip() if transcript_en else headings,
        image_url=page.image_url,
    )
    analysis_caption = f"{caption} {caption_en}".strip() if caption_en else caption
    summary = _concise_summary(
        title_en or (title if detected_lang == "en" else ""),
        desc_en or (description if detected_lang == "en" else ""),
        transcript_en or (transcript if detected_lang == "en" else ""),
    )
    return YouTubeAnalysis(
        signals=signals,
        caption=analysis_caption,
        language=detected_lang,
        summary=summary,
    )
