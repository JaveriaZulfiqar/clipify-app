"""Country for trends: a typo is never stored, the time zone only guesses, and the country reaches the YouTube requests."""
import asyncio

from app.services import regions, trends


def test_clean_accepts_known_codes_only():
    assert regions.clean(" pk ") == "PK" and regions.clean("us") == "US"
    assert regions.clean("ZZ") is None and regions.clean("") is None and regions.clean(None) is None


def test_resolve_prefers_request_then_saved_then_default():
    assert regions.resolve("GB", "IN") == "GB"
    assert regions.resolve(None, "IN") == "IN"
    assert regions.resolve("nonsense", None) == regions.DEFAULT == "PK"


def test_time_zone_guess():
    assert regions.from_timezone("Asia/Karachi") == "PK"
    assert regions.from_timezone("America/New_York") == "US"
    assert regions.from_timezone("Pacific/Nowhere") == regions.DEFAULT


def test_suggestions_use_the_countrys_region_and_language(monkeypatch):
    seen = []
    monkeypatch.setattr(trends, "_http_get_json", lambda url, params: (seen.append(params), ["q", ["a b"]])[1])
    trends.youtube_suggestions("food", "SA")
    assert seen and all(p["gl"] == "sa" and p["hl"] == "ar" for p in seen)


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._b, self.text = status, body, str(body)

    def json(self):
        return self._b


def _client(resp, calls):
    class C:
        def __init__(self, **kw): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, headers=None, params=None):
            calls.append(params)
            return resp
    return C


def test_chart_titles_are_requested_for_the_country_and_cached(monkeypatch, tmp_path):
    monkeypatch.setattr(trends, "CACHE_DIR", tmp_path)
    calls = []
    body = {"items": [{"snippet": {"title": "Big match highlights"}}, {"snippet": {"title": " "}}, {"snippet": {"title": "New drama ep 5"}}]}
    monkeypatch.setattr(trends.httpx, "AsyncClient", _client(_Resp(200, body), calls))
    assert asyncio.run(trends.youtube_chart("tok", "pk")) == ["Big match highlights", "New drama ep 5"]
    assert calls[0]["regionCode"] == "PK" and calls[0]["chart"] == "mostPopular"
    assert asyncio.run(trends.youtube_chart("tok", "PK")) == ["Big match highlights", "New drama ep 5"]
    assert len(calls) == 1                                    # second call came from the cache
    assert "Pakistan" in trends.chart_text(["x"], "PK") and trends.chart_text([], "PK") == ""


def test_chart_refusal_gives_empty_list(monkeypatch, tmp_path):
    monkeypatch.setattr(trends, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(trends.httpx, "AsyncClient", _client(_Resp(403, {"error": "scope"}), []))
    assert asyncio.run(trends.youtube_chart("tok", "US")) == []
