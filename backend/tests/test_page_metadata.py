import socket
import time
from email.message import Message
from io import BytesIO
from urllib.parse import urlsplit

import pytest
from app import page_metadata


def test_reads_public_page_preview_fields_from_html():
    html = b"""
        <title>Example Site</title>
        <meta property="og:title" content="Python &amp; software">
        <meta name="description" content="A programming guide">
        <meta property="og:image" content="../cover.png">
        <h1>Getting started</h1><h2>Python setup</h2>
    """
    headers = f"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {len(html)}\r\n\r\n"
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(headers.encode() + html)
        parts = urlsplit("http://example.org/guides/article")
        preview = page_metadata.read_page(receiver, parts, time.monotonic() + 2)
        request = sender.recv(4096)
    assert b"GET /guides/article HTTP/1.1" in request
    assert b"Host: example.org" in request
    assert preview == page_metadata.PageMetadata(
        "Python & software",
        "A programming guide",
        "Getting started Python setup",
        "http://example.org/cover.png",
    )


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.2", "169.254.169.254", "::1", "::ffff:10.0.0.2"]
)
def test_redirect_checks_destination_before_connecting(monkeypatch, address):
    fetch_page = page_metadata.fetch_page

    def redirect(url, deadline, **kwargs):
        if url == "https://example.org/share":
            return "https://internal.example/data"
        return fetch_page(url, deadline, **kwargs)

    monkeypatch.setattr(page_metadata, "fetch_page", redirect)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(0, 0, 0, "", (address, 443))])

    def unexpected_connection(*args, **kwargs):
        pytest.fail("A non-public page should be rejected before creating a socket")

    monkeypatch.setattr(socket, "socket", unexpected_connection)
    assert page_metadata.fetch_metadata("https://example.org/share") == page_metadata.PageMetadata()


def test_youtube_metadata_uses_the_public_video_title(monkeypatch):
    def fetch(url, deadline, **kwargs):
        assert url.startswith("https://www.youtube.com/oembed?")
        assert "oU9MgKC4vCg" in url and "sender_device" not in url
        assert kwargs["accept"] == "application/json"
        return page_metadata.PageMetadata("Video title from YouTube")

    monkeypatch.setattr(page_metadata, "fetch_page", fetch)
    preview = page_metadata.fetch_metadata("https://youtu.be/oU9MgKC4vCg?sender_device=pc")
    assert preview.title == "Video title from YouTube"


def test_reads_oembed_title_without_using_the_embed_markup():
    payload = b'{"title": "An animation tutorial", "html": "<iframe>ignored</iframe>"}'
    headers = (
        f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n"
    )
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(headers.encode() + payload)
        parts = urlsplit("https://www.youtube.com/oembed")
        preview = page_metadata.read_page(
            receiver, parts, time.monotonic() + 2, accept="application/json"
        )
    assert preview == page_metadata.PageMetadata(title="An animation tutorial")


@pytest.mark.parametrize(
    ("content_type", "payload", "expected"),
    [
        ("image/png", b"ab", "data:image/png;base64,YWI="),
        ("image/svg+xml", b"ab", None),
        ("image/webp", b"too large", None),
    ],
)
def test_website_preview_image_is_bounded_and_uses_only_raster_types(
    monkeypatch, content_type, payload, expected
):
    mock_response = BytesIO(payload)
    mock_response.headers = Message()
    mock_response.headers["Content-Type"] = content_type

    def fetch(url, deadline, *, accept, response_reader, max_url_length):
        assert accept == "image/*"
        return response_reader(mock_response)

    monkeypatch.setattr(page_metadata, "MAX_PREVIEW_IMAGE_BYTES", 4)
    monkeypatch.setattr(page_metadata, "fetch_page", fetch)
    assert page_metadata.fetch_preview_image("https://example.org/cover") == expected
