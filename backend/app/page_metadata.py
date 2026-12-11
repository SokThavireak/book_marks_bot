import http.client
import ipaddress
import json
import socket
import ssl
import time
from base64 import b64encode
from dataclasses import dataclass
from html.parser import HTMLParser
from threading import BoundedSemaphore, Timer
from urllib.parse import quote, urlencode, urljoin, urlsplit

from .bookmark_sources import is_facebook_video, video_metadata_source
from .url_parser import normalize_url

TLS = ssl.create_default_context()
MAX_HTML_BYTES = 128 * 1024
MAX_PREVIEW_IMAGE_BYTES = 768 * 1024
PREVIEW_IMAGE_TYPES = {"image/avif", "image/jpeg", "image/png", "image/webp"}
WEBSITE_PREVIEW_SLOTS = BoundedSemaphore(4)
PUBLIC_IPV6 = ipaddress.IPv6Network("2000::/3")


@dataclass(frozen=True)
class PageMetadata:
    title: str = ""
    description: str = ""
    headings: str = ""
    image_url: str = ""


EMPTY_PAGE = PageMetadata()


def clean(value, limit):
    return " ".join(value.replace("\x00", "").split())[:limit]


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.text = {"title": [], "h1": [], "h2": []}
        self.element = None

    def handle_starttag(self, tag, attrs):
        if tag in self.text:
            self.element = tag
        if tag == "meta":
            attrs = dict(attrs)
            name = (attrs.get("property") or attrs.get("name") or "").lower()
            value = clean(attrs.get("content") or "", 4096)
            if name and value:
                self.meta.setdefault(name, value)

    def handle_endtag(self, tag):
        if tag == self.element:
            self.element = None

    def handle_data(self, data):
        if self.element:
            self.text[self.element].append(data)

    def metadata(self, url):
        title = (
            self.meta.get("og:title") or self.meta.get("twitter:title") or " ".join(self.text["title"])
        )
        description = (
            self.meta.get("og:description")
            or self.meta.get("twitter:description")
            or self.meta.get("description", "")
        )
        headings = " ".join(self.text["h1"] + self.text["h2"])
        image = next(
            (
                self.meta[key]
                for key in ("og:image:secure_url", "og:image", "og:image:url", "twitter:image")
                if key in self.meta
            ),
            "",
        )
        return PageMetadata(
            clean(title, 512), description, clean(headings, 1024), urljoin(url, image) if image else ""
        )


def public_address(host, port):
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for _, _, _, _, sockaddr in addresses:
        address = ipaddress.ip_address(sockaddr[0])
        if (
            not address.is_global
            or address.is_multicast
            or address.is_reserved
            or (
                address.version == 6
                and (address not in PUBLIC_IPV6 or address.sixtofour or address.teredo)
            )
        ):
            raise ValueError("Page host must resolve to public addresses.")
    return addresses


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def interrupt(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def fetch_page(url, deadline, *, accept="text/html", response_reader=None, max_url_length=2048):
    normalized, host = normalize_url(url, max_length=max_url_length)
    parts = urlsplit(normalized)
    secure = parts.scheme == "https"
    default_port = 443 if secure else 80
    if parts.port is not None and parts.port != default_port:
        return None
    # Connect to validated addresses directly and keep the original hostname for TLS and HTTP.
    addresses = public_address(host, default_port)
    for family, kind, protocol, _, sockaddr in addresses:
        with socket.socket(family, kind, protocol) as sock:
            sock.settimeout(min(remaining(deadline), 1.0))
            try:
                sock.connect(sockaddr)
            except OSError:
                continue
            sock.settimeout(remaining(deadline))
            if secure:
                with TLS.wrap_socket(sock, server_hostname=host) as tls_sock:
                    return read_page(
                        tls_sock, parts, deadline, accept=accept, response_reader=response_reader
                    )
            return read_page(sock, parts, deadline, accept=accept, response_reader=response_reader)
    return None


def read_page(sock, parts, deadline, *, accept="text/html", response_reader=None):
    sock.settimeout(remaining(deadline))
    timer = Timer(remaining(deadline), interrupt, args=(sock,))
    timer.daemon = True
    timer.start()
    client = http.client.HTTPConnection(parts.hostname)
    client.sock = sock
    # Prevent http.client from opening another socket by hostname.
    client.auto_open = False
    path = quote(parts.path, safe="/%:@!$&'()*+,;=-._~")
    if parts.query:
        path += "?" + quote(parts.query, safe="/?%:@!$&'()*+,;=-._~")
    try:
        client.request(
            "GET",
            path,
            headers={"Host": parts.netloc, "User-Agent": "SmartBookmark/1.0", "Accept": accept},
        )
        with client.getresponse() as response:
            if response.status in {301, 302, 303, 307, 308}:
                return response.getheader("Location") or None
            if response.status != 200:
                return None
            if response_reader is not None:
                return response_reader(response)
            content_type = response.headers.get_content_type()
            if accept == "application/json":
                if content_type not in {"application/json", "application/json+oembed"}:
                    return None
                data = json.loads(response.read(MAX_HTML_BYTES))
                title = data.get("title") if isinstance(data, dict) else None
                return PageMetadata(title=clean(title, 512)) if isinstance(title, str) else None
            if content_type not in {"text/html", "application/xhtml+xml"}:
                return None
            encoding = response.headers.get_content_charset() or "utf-8"
            payload = response.read(MAX_HTML_BYTES)
            try:
                html = payload.decode(encoding, errors="replace")
            except (LookupError, UnicodeError):
                html = payload.decode("utf-8", errors="replace")
            parser = PageParser()
            parser.feed(html)
            parser.close()
            return parser.metadata(parts.geturl())
    finally:
        timer.cancel()
        client.close()


def read_metadata(url, deadline, *, accept="text/html"):
    try:
        for _ in range(4):
            result = fetch_page(url, deadline, accept=accept)
            if isinstance(result, PageMetadata):
                return result
            if not result:
                break
            url = urljoin(url, result)
    except (OSError, ValueError, http.client.HTTPException, AssertionError, RecursionError):
        # A blocked, unavailable or malformed page should never prevent bookmarking.
        pass
    return EMPTY_PAGE


def fetch_metadata(url):
    start = time.monotonic()
    try:
        normalized, _ = normalize_url(url)
    except ValueError:
        return EMPTY_PAGE
    parts = urlsplit(normalized)
    video = video_metadata_source(parts)
    if video:
        endpoint, target = video
        query = urlencode({"url": target, "format": "json"})
        page = read_metadata(f"{endpoint}?{query}", start + 1.8, accept="application/json")
        if page.title:
            return page
    return read_metadata(normalized, start + (5 if is_facebook_video(parts) else 2.5))


def fetch_preview_image(url):
    def receive(response):
        mime = response.headers.get_content_type()
        if mime not in PREVIEW_IMAGE_TYPES:
            return None
        payload = response.read(MAX_PREVIEW_IMAGE_BYTES + 1)
        if 0 < len(payload) <= MAX_PREVIEW_IMAGE_BYTES:
            return (mime, payload)
        return None

    deadline = time.monotonic() + 2.5
    try:
        for _ in range(4):
            result = fetch_page(
                url, deadline, accept="image/*", response_reader=receive, max_url_length=4096
            )
            if isinstance(result, tuple):
                mime, payload = result
                return f"data:{mime};base64,{b64encode(payload).decode('ascii')}"
            if not result:
                break
            url = urljoin(url, result)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    return None


def website_preview(url):
    if not WEBSITE_PREVIEW_SLOTS.acquire(blocking=False):
        return EMPTY_PAGE, None
    try:
        page = fetch_metadata(url)
        return page, fetch_preview_image(page.image_url) if page.image_url else None
    finally:
        WEBSITE_PREVIEW_SLOTS.release()
