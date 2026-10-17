"""SSRF guard for user-supplied URLs (app/services/url_safety.py).
Offline: IP-literal addresses need no DNS, and HTTP is mocked with httpx.MockTransport."""
import asyncio
import importlib.util
import pathlib

import httpx
import pytest

_spec = importlib.util.spec_from_file_location(
    "url_safety", pathlib.Path(__file__).resolve().parent.parent / "app" / "services" / "url_safety.py")
us = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(us)

PUBLIC = "http://93.184.216.34/page"  # a public address (example.com), used as a literal so no DNS is needed


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost/", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/",
    "http://192.168.1.1/", "http://172.16.0.9/", "http://[::1]/", "http://0.0.0.0/", "http://100.64.0.1/",
])
def test_internal_addresses_are_blocked(url):
    with pytest.raises(us.UnsafeURL):
        us.check_public_url(url)


@pytest.mark.parametrize("url", [
    "ftp://93.184.216.34/", "file:///etc/passwd", "gopher://93.184.216.34/", "http://", "http://user:pw@93.184.216.34/", "",
])
def test_non_http_or_odd_urls_are_blocked(url):
    with pytest.raises(us.UnsafeURL):
        us.check_public_url(url)


def test_public_address_is_allowed():
    assert us.check_public_url(PUBLIC) == PUBLIC
    assert us.check_public_url("https://1.1.1.1/")


def _fetch(handler, url=PUBLIC):
    return asyncio.run(us.fetch_public_text(url, transport=httpx.MockTransport(handler)))


def test_fetch_returns_text():
    assert _fetch(lambda r: httpx.Response(200, text="<p>hello</p>")) == "<p>hello</p>"


def test_redirect_to_internal_address_is_blocked():
    def handler(request):
        if request.url.host == "93.184.216.34":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})
        return httpx.Response(200, text="secret")
    with pytest.raises(us.UnsafeURL):
        _fetch(handler)


def test_redirect_to_public_address_is_followed():
    def handler(request):
        if request.url.path == "/page":
            return httpx.Response(302, headers={"location": "http://1.1.1.1/final"})
        return httpx.Response(200, text="done")
    assert _fetch(handler) == "done"


def test_redirect_loop_stops():
    with pytest.raises(us.UnsafeURL):
        _fetch(lambda r: httpx.Response(302, headers={"location": "http://1.1.1.1/again"}))


def test_oversized_body_is_truncated():
    body = "x" * (us.MAX_BYTES * 2)
    assert len(_fetch(lambda r: httpx.Response(200, text=body))) <= us.MAX_BYTES


def test_http_error_is_raised():
    with pytest.raises(httpx.HTTPStatusError):
        _fetch(lambda r: httpx.Response(404, text="no"))
