import ipaddress
import re
from urllib.parse import urlsplit, urlunsplit

URL_CANDIDATE = re.compile(r"""(?<![\w:/])https?://[^\s<>"\x00-\x1f]+""", re.IGNORECASE)
HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def normalize_url(value: str, *, max_length: int = 2048) -> tuple[str, str]:
    """Return the identity URL and ASCII domain without contacting the host."""
    if not isinstance(value, str) or not 1 <= len(value) <= max_length:
        raise ValueError(f"Enter an HTTP or HTTPS URL of up to {max_length} characters.")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in '\\<>"' for c in value):
        raise ValueError("URL contains invalid characters.")
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or parts.username is not None or not parts.hostname:
            raise ValueError
        domain = parts.hostname.rstrip(".").encode("idna").decode("ascii").lower()
        if ":" in domain:
            domain = str(ipaddress.IPv6Address(domain))
            authority = f"[{domain}]"
        else:
            if len(domain) > 253 or not all(HOST_LABEL.fullmatch(label) for label in domain.split(".")):
                raise ValueError
            authority = domain
        if parts.netloc.startswith("[") and not re.fullmatch(r"\[[^\]]+\](?::\d+)?", parts.netloc):
            raise ValueError
        port = parts.port
        if parts.netloc.endswith(":") or port == 0:
            raise ValueError
        if port is not None and port != {"http": 80, "https": 443}[parts.scheme]:
            authority += f":{port}"
        if re.search(r"%(?![0-9a-fA-F]{2})", parts.path + parts.query + parts.fragment):
            raise ValueError
        # Preserve hash routes, query order and path case as each can identify distinct content.
        return urlunsplit(
            (parts.scheme, authority, parts.path or "/", parts.query, parts.fragment)
        ), domain
    except (ValueError, UnicodeError):
        raise ValueError("Enter a valid HTTP or HTTPS URL without embedded credentials.") from None


def extract_urls(text: str) -> list[str]:
    urls = []
    for match in URL_CANDIDATE.finditer(text):
        url = match.group().rstrip(".,;:!?'")
        for opening, closing in (("(", ")"), ("[", "]"), ("{", "}")):
            while url.endswith(closing) and url.count(closing) > url.count(opening):
                url = url[:-1]
        try:
            normalize_url(url)
        except ValueError:
            continue
        urls.append(url)
        if len(urls) == 20:
            break
    return urls
