"""Facebook Reel stats: a refused metric is None (not 0), one bad metric name does not blank the rest, total refusal says what to do."""
import asyncio

from app.services import analytics


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = str(body)

    def json(self):
        return self._body


def _client(routes):
    """routes: function(url, params) -> _Resp"""
    class C:
        def __init__(self, **kw): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, params=None): return routes(url, params or {})
    return C


def _run(monkeypatch, routes):
    monkeypatch.setattr(analytics.httpx, "AsyncClient", _client(routes))
    return asyncio.run(analytics.pull_facebook_stats("123", "tok"))


def _ok_metric(name, value):
    return _Resp(200, {"data": [{"name": name, "values": [{"value": value}]}]})


def test_full_set_of_numbers(monkeypatch):
    def routes(url, p):
        if not url.endswith("video_insights"):
            return _Resp(200, {"likes": {"summary": {"total_count": 3}}, "comments": {"summary": {"total_count": 5}}})
        m = p["metric"]
        return {"blue_reels_play_count": _ok_metric(m, 120), "post_video_avg_time_watched": _ok_metric(m, 8500),
                "post_video_likes_by_reaction_type": _ok_metric(m, {"like": 4, "love": 2}),
                "post_video_social_actions": _ok_metric(m, {"COMMENT": 6, "SHARE": 2})}[m]
    r = _run(monkeypatch, routes)
    assert (r["views"], r["likes"], r["comments"], r["shares"], r["watch_time_seconds"]) == (120, 6, 5, 2, 8.5)


def test_retired_metric_name_falls_back_and_others_survive(monkeypatch):
    def routes(url, p):
        if not url.endswith("video_insights"):
            return _Resp(200, {"likes": {"summary": {"total_count": 1}}, "comments": {"summary": {"total_count": 0}}})
        if p["metric"] == "blue_reels_play_count":
            return _Resp(400, {"error": "not a valid metric"})
        if p["metric"] == "post_video_views":
            return _ok_metric(p["metric"], 40)
        return _Resp(400, {"error": "nope"})
    r = _run(monkeypatch, routes)
    assert r["views"] == 40 and r["likes"] == 1 and r["comments"] == 0
    assert r["shares"] is None and r["watch_time_seconds"] is None        # refused -> unknown, never 0


def test_insights_refused_but_counts_allowed(monkeypatch):
    def routes(url, p):
        if url.endswith("video_insights"):
            return _Resp(403, {"error": "read_insights permission missing"})
        return _Resp(200, {"likes": {"summary": {"total_count": 2}}, "comments": {"summary": {"total_count": 4}}})
    r = _run(monkeypatch, routes)
    assert r["views"] is None and r["likes"] == 2 and r["comments"] == 4 and r["missing"]


def test_everything_refused_raises_with_instruction(monkeypatch):
    try:
        _run(monkeypatch, lambda url, p: _Resp(403, {"error": "Missing Permissions"}))
    except RuntimeError as e:
        assert "reconnect Facebook" in str(e) and "read_insights" in str(e)
    else:
        raise AssertionError("should raise")


def test_comment_reader_returns_texts_and_survives_refusal(monkeypatch):
    monkeypatch.setattr(analytics.httpx, "AsyncClient", _client(lambda u, p: _Resp(200, {"data": [{"message": " nice one "}, {"id": "x"}, {"message": "More please"}]})))
    assert asyncio.run(analytics.fetch_facebook_comments("tok", "123")) == ["nice one", "More please"]
    monkeypatch.setattr(analytics.httpx, "AsyncClient", _client(lambda u, p: _Resp(403, {"error": "Missing Permissions"})))
    assert asyncio.run(analytics.fetch_facebook_comments("tok", "123")) == []
