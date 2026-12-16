"""Lightweight automatic language detection and translation to English for topic/tag analysis."""

import json
import os
from functools import lru_cache
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"


def needs_translation(text: str) -> bool:
    return bool(text and any(ord(ch) > 127 for ch in text))


def detect_script_language(text: str) -> str:
    if not text:
        return ""
    if any("\u1780" <= ch <= "\u17ff" for ch in text):
        return "km"
    if any("\u3040" <= ch <= "\u30ff" for ch in text):
        return "ja"
    if any("\uac00" <= ch <= "\ud7af" for ch in text):
        return "ko"
    if any("\u0e00" <= ch <= "\u0e7f" for ch in text):
        return "th"
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return "zh"
    return ""


@lru_cache(maxsize=256)
def detect_and_translate(text: str) -> tuple[str, str]:
    """Auto-detect source language and translate non-ASCII text to English.

    Returns (translated_english, detected_language_code).
    Returns ("", "en") for ASCII text or ("", "") on failure/offline.
    """
    cleaned = " ".join((text or "").split())[:1200]
    if not cleaned:
        return "", ""
    if not needs_translation(cleaned):
        return "", "en"
    if os.getenv("BOOKMARK_DISABLE_TRANSLATE", "").lower() in {"1", "true", "yes"}:
        return "", ""
    query = urlencode({"client": "gtx", "sl": "auto", "tl": "en", "dt": "t", "q": cleaned})
    req = Request(f"{TRANSLATE_URL}?{query}", headers={"User-Agent": "SmartBookmark/1.0"})
    try:
        with urlopen(req, timeout=2.5) as response:
            if response.status != 200:
                return "", ""
            data = json.loads(response.read(65536).decode("utf-8", errors="replace"))
    except (OSError, URLError, ValueError, TimeoutError):
        return "", ""
    if not isinstance(data, list) or not data or not isinstance(data[0], list):
        return "", ""
    detected = data[2] if len(data) > 2 and isinstance(data[2], str) else ""
    if not detected or detected == "en":
        detected = detect_script_language(cleaned) or detected
    parts = [
        segment[0]
        for segment in data[0]
        if isinstance(segment, list) and segment and isinstance(segment[0], str)
    ]
    translated = " ".join(" ".join(parts).split())
    if translated.casefold() == cleaned.casefold():
        return "", detected or "en"
    return translated, detected


def translate_to_english(text: str) -> str:
    return detect_and_translate(text)[0]
