"""The second language-model provider: when it is used, when it is not, and that nothing changes without it."""
import asyncio
import pathlib
import sys

import pytest

pytest.importorskip("httpx")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402

from app.services import llm_provider as lp  # noqa: E402

OK = {"choices": [{"message": {"content": "hello"}}]}
FALLBACK_URL = "https://fallback.example/v1/chat/completions"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g-key")
    for k in ("FALLBACK_LLM_URL", "FALLBACK_LLM_KEY", "FALLBACK_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(asyncio, "sleep", _no_sleep)
    for k in lp.stats:
        lp.stats[k] = 0 if k != "last_fallback_at" else None


async def _no_sleep(*_a, **_k):
    return None


def enable_fallback(monkeypatch):
    monkeypatch.setenv("FALLBACK_LLM_URL", FALLBACK_URL)
    monkeypatch.setenv("FALLBACK_LLM_KEY", "f-key")
    monkeypatch.setenv("FALLBACK_LLM_MODEL", "fb-model")


def quota_429():
    return httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": "Rate limit reached. Please try again in 1h2m3.5s."}})


def run(handler, payload=None):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await lp.post_chat(client, payload or {"model": "m", "messages": []})
    return asyncio.run(go())


def test_not_configured_until_all_three_set(monkeypatch):
    assert lp.fallback_config() is None
    monkeypatch.setenv("FALLBACK_LLM_URL", FALLBACK_URL)
    monkeypatch.setenv("FALLBACK_LLM_KEY", "k")
    assert lp.fallback_config() is None
    monkeypatch.setenv("FALLBACK_LLM_MODEL", "m")
    assert lp.fallback_config()["model"] == "m"


def test_plain_http_fallback_url_is_ignored(monkeypatch):
    enable_fallback(monkeypatch)
    monkeypatch.setenv("FALLBACK_LLM_URL", "http://insecure.example/v1/chat/completions")
    assert lp.fallback_config() is None


def test_groq_success_never_touches_the_fallback(monkeypatch):
    enable_fallback(monkeypatch)
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200, json=OK)
    r = run(handler)
    assert r.status_code == 200 and len(seen) == 1 and "groq.com" in seen[0]
    assert lp.stats["groq_ok"] == 1 and lp.stats["fallback_ok"] == 0


def test_daily_quota_switches_to_fallback_at_once(monkeypatch):
    enable_fallback(monkeypatch)
    calls = []

    def handler(req):
        calls.append(req)
        if "groq.com" in str(req.url):
            return quota_429()
        return httpx.Response(200, json=OK)
    r = run(handler, {"model": "openai/gpt-oss-120b", "messages": [{"role": "user", "content": "x"}]})
    assert r.status_code == 200
    assert len(calls) == 2, "a daily quota must not be retried: the wait is hours"
    fb = calls[1]
    assert str(fb.url) == FALLBACK_URL and fb.headers["authorization"] == "Bearer f-key"
    assert b'"model":"fb-model"' in fb.content.replace(b" ", b"")
    assert lp.stats["fallback_ok"] == 1 and lp.stats["last_fallback_at"]


def test_short_limit_is_retried_on_groq_first(monkeypatch):
    enable_fallback(monkeypatch)
    n = {"groq": 0}

    def handler(req):
        if "groq.com" in str(req.url):
            n["groq"] += 1
            if n["groq"] == 1:
                return httpx.Response(429, json={"error": {"code": "rate_limit_exceeded", "message": "Please try again in 2.1s."}})
            return httpx.Response(200, json=OK)
        raise AssertionError("fallback must not be used for a 2-second limit")
    assert run(handler).status_code == 200 and n["groq"] == 2


def test_outage_5xx_uses_fallback(monkeypatch):
    enable_fallback(monkeypatch)
    r = run(lambda req: httpx.Response(503, text="down") if "groq.com" in str(req.url) else httpx.Response(200, json=OK))
    assert r.status_code == 200 and lp.stats["fallback_ok"] == 1


def test_groq_unreachable_uses_fallback(monkeypatch):
    enable_fallback(monkeypatch)

    def handler(req):
        if "groq.com" in str(req.url):
            raise httpx.ConnectError("no route")
        return httpx.Response(200, json=OK)
    assert run(handler).status_code == 200


def test_bad_request_is_our_mistake_and_is_not_forwarded(monkeypatch):
    enable_fallback(monkeypatch)
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(400, json={"error": {"message": "bad"}})
    assert run(handler).status_code == 400 and len(seen) == 1


def test_without_fallback_the_groq_error_comes_back_unchanged():
    r = run(lambda req: quota_429())
    assert r.status_code == 429 and "1h2m3.5s" in r.text   # llm_errors.as_http_error reads the wait time from this


def test_both_fail_returns_groqs_error_not_the_fallbacks(monkeypatch):
    enable_fallback(monkeypatch)
    r = run(lambda req: quota_429() if "groq.com" in str(req.url) else httpx.Response(500, text="fb broken"))
    assert r.status_code == 429 and lp.stats["fallback_failed"] == 1


def test_without_fallback_unreachable_raises():
    def handler(req):
        raise httpx.ConnectError("no route")
    with pytest.raises(httpx.ConnectError):
        run(handler)


def test_sync_version_follows_the_same_rules(monkeypatch):
    enable_fallback(monkeypatch)
    urls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        urls.append(url)
        return quota_429() if "groq.com" in url else httpx.Response(200, json=OK)
    monkeypatch.setattr(httpx, "post", fake_post)
    r = lp.post_chat_sync({"model": "m", "messages": []}, timeout=5)
    assert r.status_code == 200 and urls == [lp.GROQ_URL, FALLBACK_URL]


def test_sync_without_fallback_returns_groq_error(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: quota_429())
    assert lp.post_chat_sync({"model": "m", "messages": []}).status_code == 429


def test_small_budget_gpt_oss_call_gets_low_reasoning_effort():
    out = lp.budget_reasoning({"model": "openai/gpt-oss-120b", "max_tokens": 250, "messages": []})
    assert out["reasoning_effort"] == "low"


def test_reasoning_effort_left_alone_when_stated_or_budget_is_large():
    stated = {"model": "openai/gpt-oss-120b", "max_tokens": 250, "reasoning_effort": "medium"}
    assert lp.budget_reasoning(stated) is stated
    big = {"model": "openai/gpt-oss-120b", "max_tokens": 4000}
    assert lp.budget_reasoning(big) is big
    other = {"model": "llama-3.3-70b", "max_tokens": 250}
    assert lp.budget_reasoning(other) is other
    assert "reasoning_effort" not in {"model": "openai/gpt-oss-120b"}                     # no max_tokens: untouched
    assert lp.budget_reasoning({"model": "openai/gpt-oss-120b"}) == {"model": "openai/gpt-oss-120b"}


def test_post_chat_sends_the_capped_payload(monkeypatch):
    seen = {}

    def handler(request):
        import json
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    run(handler, {"model": "openai/gpt-oss-120b", "max_tokens": 250, "messages": []})
    assert seen["reasoning_effort"] == "low"
