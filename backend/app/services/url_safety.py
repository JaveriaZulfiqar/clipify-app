"""Safe fetching of a user-supplied URL (SSRF guard).

`/input/submit-url` downloads whatever address the user types. Without a guard
that address can point INSIDE the server's network — `localhost`, the MinIO and
Redis containers, or the cloud metadata service (169.254.169.254) — and the
page text would be handed back to the user. This module only lets a request go
to a public internet address: http/https only, every hostname resolved first
and rejected if ANY result is private, loopback, link-local, reserved or
multicast, and every redirect hop checked the same way. The body is read with
a size cap.

Known limit: the name is resolved once for the check and again by the HTTP
client when it connects, so a hostile DNS server could in theory change its
answer in between ("DNS rebinding"). For this prototype the check removes the
direct cases; a production service would pin the connection to the checked IP.
"""
import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

MAX_REDIRECTS = 3
MAX_BYTES = 1_000_000
ALLOWED_SCHEMES = {"http", "https"}


class UnsafeURL(ValueError):
    """The address is not a public http(s) URL."""


def _resolve(host: str, port: int) -> list[str]:
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)})
    except socket.gaierror as e:
        raise UnsafeURL(f"Could not resolve that address ({host}).") from e


def check_public_url(url: str) -> str:
    """Returns the URL if it points at a public address, else raises UnsafeURL."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURL("Only http and https links are allowed.")
    if not parsed.hostname:
        raise UnsafeURL("That link has no host name.")
    if parsed.username or parsed.password:
        raise UnsafeURL("Links with a username or password are not allowed.")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    for address in _resolve(parsed.hostname, port):
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:  # private, loopback, link-local, reserved, multicast, unspecified
            raise UnsafeURL("That link points to a private or internal address, so it can't be fetched.")
    return parsed.geturl()


async def fetch_public_text(url: str, timeout: float = 10.0, transport: httpx.AsyncBaseTransport | None = None) -> str:
    """The response body of a public URL as text (at most MAX_BYTES), following
    at most MAX_REDIRECTS redirects and re-checking each hop."""
    current = url
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, transport=transport) as client:
        for _ in range(MAX_REDIRECTS + 1):
            await asyncio.to_thread(check_public_url, current)
            async with client.stream("GET", current, headers={"User-Agent": "ClipifyBot/1.0"}) as resp:
                if resp.is_redirect and resp.headers.get("location"):
                    current = urljoin(current, resp.headers["location"])
                    continue
                resp.raise_for_status()
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return bytes(body[:MAX_BYTES]).decode(resp.encoding or "utf-8", errors="replace")
    raise UnsafeURL("Too many redirects.")
