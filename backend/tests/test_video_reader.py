import os
import shutil
import subprocess
from email.message import Message
from io import BytesIO
from pathlib import Path

import pytest
from app import video_reader as video


class Response(BytesIO):
    def __init__(self, data, mime):
        super().__init__(data)
        self.headers = Message()
        self.headers["Content-Type"] = mime

    def getheader(self, name):
        return self.headers.get(name)


@pytest.mark.parametrize(
    ("page", "cdn", "markup"),
    [
        (
            "https://www.facebook.com/reel/123",
            "https://media.fbcdn.net/a.mp4",
            '<meta property="og:video" content="{}">',
        ),
        (
            "https://www.instagram.com/reel/example/",
            "https://s.cdninstagram.com/b.mp4",
            '<script>{{"video_url":"{}"}}</script>',
        ),
        (
            "https://www.tiktok.com/@example/video/123",
            "https://v.tiktokcdn-us.com/c.mp4",
            '<script>{{"playAddr":"{}"}}</script>',
        ),
    ],
)
def test_downloads_actual_video_from_its_provider(tmp_path, monkeypatch, page, cdn, markup):
    html = markup.format(cdn.replace("/", r"\/") if "<script>" in markup else cdn)
    calls = []

    def fetch(url, deadline, *, accept, response_reader, max_url_length):
        calls.append(url)
        if url == page:
            return response_reader(Response(html.encode(), "text/html"))
        assert url == cdn
        return response_reader(Response(b"actual media bytes", "video/mp4"))

    monkeypatch.setattr(video.page_metadata, "fetch_page", fetch)
    assert video._download(page, tmp_path).read_bytes() == b"actual media bytes"
    assert calls == [page, cdn]


def test_preview_resolves_public_media_without_reading_video_bytes(monkeypatch):
    page = "https://www.facebook.com/reel/123"
    cdn = "https://media.fbcdn.net/a.mp4"

    def fetch(url, deadline, *, accept, response_reader, max_url_length):
        if url == page:
            html = f'<meta property="og:video" content="{cdn}">'
            return response_reader(Response(html.encode(), "text/html"))
        assert url == cdn
        response = Response(b"media", "video/mp4")
        result = response_reader(response)
        assert response.tell() == 0
        return result

    monkeypatch.setattr(video.page_metadata, "fetch_page", fetch)
    assert video.resolve_preview(page) == cdn


@pytest.mark.parametrize(
    "other",
    [
        "https://evil.invalid/x",
        "https://facebook.com.evil.invalid/video",
        "https://www.instagram.com/video",
        "http://video.fbcdn.net/video",
        "https://127.0.0.1/x",
    ],
)
def test_foreign_or_insecure_redirect_rejected(tmp_path, monkeypatch, other):
    calls = []

    def redirect(url, *args, **kwargs):
        calls.append(url)
        return other

    monkeypatch.setattr(video.page_metadata, "fetch_page", redirect)
    link = "https://fb.watch/example"
    with pytest.raises(video.VideoUnavailable, match="Upload the video file"):
        video._download(link, tmp_path)
    assert calls == [link]


def test_no_title_or_description_is_used_as_content(tmp_path, monkeypatch):
    def blocked(url, deadline, *, accept, response_reader, max_url_length):
        return response_reader(Response(b"<title>Learn coding</title>", "text/html"))

    monkeypatch.setattr(video.page_metadata, "fetch_page", blocked)
    with pytest.raises(video.VideoUnavailable, match="Upload the video file"):
        video._download("https://www.tiktok.com/video", tmp_path)


def test_excessive_download_is_stopped(tmp_path, monkeypatch):
    def oversized(url, deadline, *, accept, response_reader, max_url_length):
        response = Response(b"abcdef", "video/mp4")
        return response_reader(response)

    monkeypatch.setattr(video.page_metadata, "fetch_page", oversized)
    monkeypatch.setattr(video, "MAX_BYTES", 5)
    with pytest.raises(video.VideoUnavailable, match="64 MiB"):
        video._download("https://www.facebook.com/video", tmp_path)


@pytest.mark.skipif(os.name != "nt", reason="Exercises native Windows OCR")
def test_reads_different_captions_at_start_and_end_of_real_video(tmp_path, monkeypatch):
    pytest.importorskip("imageio_ffmpeg")
    font = Path(os.environ["WINDIR"]) / "Fonts" / "arial.ttf"
    if not font.exists():
        pytest.skip("Requires Arial for the video fixture")
    monkeypatch.delenv("VIDEO_VISION_MODEL", raising=False)
    shutil.copy(font, tmp_path)
    caption = "drawtext=fontfile=arial.ttf:fontsize=42:fontcolor=black:x=40:y=120"
    target = tmp_path / "movie.mp4"
    subprocess.run(
        [
            video._ffmpeg(),
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=white:s=640x360:d=6",
            "-vf",
            (
                f"{caption}:text=Python programming:enable='lt(t,3)',"
                f"{caption}:text=Database tutorial:enable='gte(t,3)'"
            ),
            "-pix_fmt",
            "yuv420p",
            str(target),
        ],
        cwd=tmp_path,
        check=True,
        timeout=20,
    )
    result = video.read_video_file(target).lower()
    assert "python programming" in result
    assert "database tutorial" in result


def test_local_whisper_detects_language_and_translates_to_english(tmp_path, monkeypatch):
    wav = tmp_path / "audio.wav"

    def run(args, deadline):
        assert args[args.index("-l") + 1] == "auto"
        assert "--translate" in args
        (tmp_path / "transcription.txt").write_text("Learn programming", encoding="utf8")

    monkeypatch.setattr(video, "_run", run)
    assert video._transcribe(wav, "whisper-cli", "model.bin", 42) == "Learn programming"


@pytest.mark.skipif(os.name != "nt", reason="Exercises native Windows speech")
def test_recognizes_audio_from_a_real_spoken_video(tmp_path, monkeypatch):
    pytest.importorskip("imageio_ffmpeg")
    monkeypatch.delenv("VIDEO_VISION_MODEL", raising=False)
    monkeypatch.delenv("VIDEO_WHISPER_MODEL", raising=False)
    check = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            (
                "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
                "$e=[System.Speech.Recognition.SpeechRecognitionEngine]::new(); "
                "$e.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new()); "
                "$e.RecognizerInfo.Culture.Name; $e.Dispose()"
            ),
        ],
        capture_output=True,
        check=False,
        timeout=10,
    )
    if check.returncode or not check.stdout.strip().startswith(b"en-"):
        pytest.skip("Requires access to an English Windows speech recognition profile")
    audio = tmp_path / "speech.wav"
    target = tmp_path / "speech.mp4"
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            (
                "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
                "$v=[System.Speech.Synthesis.SpeechSynthesizer]::new(); "
                "$v.SetOutputToWaveFile($env:BOOKMARK_TEST_WAVE); "
                "$v.Speak('Today we are learning about computer programming. A database stores information.'); "
                "$v.Dispose()"
            ),
        ],
        env={**os.environ, "BOOKMARK_TEST_WAVE": str(audio)},
        timeout=15,
        check=True,
    )
    subprocess.run(
        [
            video._ffmpeg(),
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=640x360",
            "-i",
            str(audio),
            "-shortest",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ],
        check=True,
        timeout=20,
    )
    result = video.read_video_file(target).lower()
    assert "speech excerpt:" in result and "computer programming" in result
