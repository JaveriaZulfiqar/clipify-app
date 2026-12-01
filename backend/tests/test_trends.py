"""The trends source: each part may fail alone, nothing is invented, results are cached, a Google refusal is remembered."""
import pathlib
import sys

import pytest

httpx = pytest.importorskip("httpx")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import trends  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(trends, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(trends.time, "sleep", lambda s: None)


def suggest_ok(url, params):
    q = params["q"]
    return [q, [q, f"{q} routine", f"{q} for beginners", "gym motivation"]]


def test_suggestions_are_deduplicated_and_never_the_bare_topic(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", suggest_ok)
    out = trends.youtube_suggestions("fitness", "PK")
    assert "fitness" not in [o.lower() for o in out]
    assert len(out) == len({o.lower() for o in out})
    assert "fitness routine" in out and "gym motivation" in out


def test_one_failing_suggestion_request_does_not_lose_the_rest(monkeypatch):
    def flaky(url, params):
        if params["q"].startswith("why"):
            raise httpx.ConnectError("down")
        return suggest_ok(url, params)
    monkeypatch.setattr(trends, "_http_get_json", flaky)
    assert "fitness routine" in trends.youtube_suggestions("fitness")


def test_google_trends_refusing_still_returns_the_suggestions(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", suggest_ok)

    def refused(q, geo):
        raise RuntimeError("The request failed: Google returned a response with code 429")
    monkeypatch.setattr(trends, "_pytrends_related", refused)
    text = trends.fetch("fitness", "PK")
    assert "People are searching YouTube for" in text and "Google Trends" not in text


def test_a_google_refusal_is_remembered_so_the_next_topic_does_not_wait(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", suggest_ok)
    calls = []

    def refused(q, geo):
        calls.append(q)
        raise RuntimeError("code 429")
    monkeypatch.setattr(trends, "_pytrends_related", refused)
    trends.fetch("fitness", "PK")
    n = len(calls)
    trends.fetch("cooking", "PK")
    assert len(calls) == n, "after a refusal Google Trends is not asked again for a while"


def test_trends_data_is_added_when_google_answers(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", suggest_ok)
    monkeypatch.setattr(trends, "_pytrends_related", lambda q, geo: {"top": ["family fitness"], "rising": ["rep fitness"]})
    text = trends.fetch("fitness", "PK")
    assert "rep fitness" in text and "family fitness" in text and "People are searching" in text


def test_empty_pakistan_table_falls_back_to_world_wide(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", lambda u, p: [p["q"], []])
    seen = []

    def related(q, geo):
        seen.append(geo)
        return {"top": [], "rising": []} if geo else {"top": ["zumba"], "rising": []}
    monkeypatch.setattr(trends, "_pytrends_related", related)
    assert "zumba" in trends.fetch("fitness", "PK") and seen == ["PK", ""]


def test_nothing_from_anywhere_is_an_empty_string_not_the_query(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", lambda u, p: (_ for _ in ()).throw(httpx.ConnectError("offline")))
    monkeypatch.setattr(trends, "_pytrends_related", lambda q, geo: (_ for _ in ()).throw(RuntimeError("offline")))
    assert trends.fetch("fitness", "PK") == ""


def test_second_call_is_served_from_the_cache(monkeypatch):
    n = {"http": 0}

    def counting(url, params):
        n["http"] += 1
        return suggest_ok(url, params)
    monkeypatch.setattr(trends, "_http_get_json", counting)
    monkeypatch.setattr(trends, "_pytrends_related", lambda q, geo: {"top": ["a"], "rising": []})
    first = trends.fetch("fitness", "PK")
    used = n["http"]
    assert trends.fetch("fitness", "PK") == first and n["http"] == used


def test_blank_query_asks_nobody(monkeypatch):
    monkeypatch.setattr(trends, "_http_get_json", lambda u, p: pytest.fail("no request for a blank topic"))
    assert trends.fetch("   ") == ""
