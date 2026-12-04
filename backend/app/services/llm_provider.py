"""One place that talks to the language model, with a second provider as a safety net.

Every chat-completion call in the app (script, hooks, safety gate, scene plan, thumbnail text, translation, insights ...) goes through
`post_chat` / `post_chat_sync`. They try Groq first. If Groq answers 429 (quota), 5xx or does not answer at all, the same request is sent
to a second OpenAI-compatible provider, *if one is configured*. Nothing changes when none is configured: the Groq response is returned
exactly as before, so a missing fallback never makes anything worse.

Configure the fallback with three environment variables (any OpenAI-compatible chat endpoint works; check the provider's free-tier terms
yourself before relying on it):

    FALLBACK_LLM_URL    e.g. https://api.cerebras.ai/v1/chat/completions
                        or   https://generativelanguage.googleapis.com/v1beta/openai/chat/completions
    FALLBACK_LLM_KEY    the provider's API key
    FALLBACK_LLM_MODEL  e.g. gpt-oss-120b (Cerebras) or gemini-2.5-flash (Google)

The response object is a normal httpx.Response in both cases, so callers need no changes besides where they send the request.
"""
import asyncio
import logging
import os
import re
import time

import httpx

log = logging.getLogger("uvicorn.error")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_ATTEMPTS = 3
# A short per-minute limit clears in seconds, so waiting is fine. A daily quota says "try again in 1h..." and waiting for it would hang
# the request: with a fallback configured we switch at once instead of sleeping.
MAX_WAIT_SECONDS = 15.0

# What actually happened since the process started: shown on the health page so an operator can see that the fallback was used.
stats = {"groq_ok": 0, "groq_failed": 0, "fallback_ok": 0, "fallback_failed": 0, "last_fallback_at": None}


def fallback_config() -> dict | None:
    url = (os.getenv("FALLBACK_LLM_URL") or "").strip()
    key = (os.getenv("FALLBACK_LLM_KEY") or "").strip()
    model = (os.getenv("FALLBACK_LLM_MODEL") or "").strip()
    if url and key and model and url.startswith("https://"):
        return {"url": url, "key": key, "model": model}
    return None


def groq_key() -> str | None:
    return os.getenv("GROQ_API_KEY") or None


def should_fall_back(response: httpx.Response | None) -> bool:
    """True when Groq did not give a usable answer for a reason a second provider can fix (quota, outage). A 400 or 401 is our own
    mistake (bad request, bad key): a second provider would not help, so those are returned as they are."""
    if response is None:
        return True
    return response.status_code == 429 or response.status_code >= 500


def wait_seconds_from_429(response: httpx.Response) -> float | None:
    """Seconds to wait if this is a short per-minute limit, else None (a daily quota or another kind of 429)."""
    try:
        error = response.json().get("error", {})
    except ValueError:
        return None
    if error.get("code") != "rate_limit_exceeded":
        return None
    message = error.get("message", "")
    if re.search(r"try again in \d+[hm]", message):
        return None  # hours or minutes away: a daily or long limit
    m = re.search(r"try again in ([\d.]+)s", message)
    return float(m.group(1)) + 0.5 if m else 2.0


def budget_reasoning(payload: dict) -> dict:
    """gpt-oss models think before they answer and the thinking is counted against max_tokens. With a small budget and the default
    effort the whole budget goes on thinking, the reply comes back EMPTY with status 200, and every caller that parses JSON quietly
    used its fallback (found on the thumbnail planner: a 250-token budget returned an empty reply every time, so every thumbnail was
    planned from generic defaults). A call with a small budget and no stated effort is therefore sent with effort "low"."""
    max_tokens = payload.get("max_tokens")
    if "gpt-oss" in str(payload.get("model", "")) and "reasoning_effort" not in payload and isinstance(max_tokens, int) and 0 < max_tokens < 2000:
        return {**payload, "reasoning_effort": "low"}
    return payload


def _fallback_payload(payload: dict, cfg: dict) -> dict:
    out = dict(payload)
    out["model"] = cfg["model"]
    return out


def _headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _note_fallback(ok: bool) -> None:
    stats["fallback_ok" if ok else "fallback_failed"] += 1
    stats["last_fallback_at"] = int(time.time())


async def post_chat(client: httpx.AsyncClient, payload: dict) -> httpx.Response:
    """Groq with the short-limit retry, then the fallback provider if Groq is exhausted. Returns the last response."""
    payload = budget_reasoning(payload)
    response: httpx.Response | None = None
    cfg = fallback_config()
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = await client.post(GROQ_URL, headers=_headers(groq_key() or ""), json=payload)
        except (httpx.TransportError, httpx.TimeoutException) as e:
            log.warning("groq request failed: %s", e)
            response = None
            if attempt < MAX_ATTEMPTS - 1 and not cfg:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            break
        if response.status_code >= 500:
            if attempt < MAX_ATTEMPTS - 1 and not cfg:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            break
        if response.status_code != 429:
            break
        wait = wait_seconds_from_429(response)
        if wait is None or wait > MAX_WAIT_SECONDS or attempt == MAX_ATTEMPTS - 1:
            break  # a long limit, another kind of 429, or out of attempts
        await asyncio.sleep(wait)

    if response is not None and not should_fall_back(response):
        stats["groq_ok"] += 1
        return response
    stats["groq_failed"] += 1
    if not cfg:
        if response is None:
            raise httpx.ConnectError("The language-model service could not be reached.")
        return response
    log.warning("switching to the fallback language model (groq status: %s)", getattr(response, "status_code", "no answer"))
    try:
        fb = await client.post(cfg["url"], headers=_headers(cfg["key"]), json=_fallback_payload(payload, cfg))
    except (httpx.TransportError, httpx.TimeoutException) as e:
        _note_fallback(False)
        log.warning("fallback language model failed: %s", e)
        if response is None:
            raise
        return response
    _note_fallback(fb.status_code == 200)
    # If the fallback also failed, the caller sees Groq's error: it names the real problem (quota) and carries the wait time.
    return fb if fb.status_code == 200 or response is None else response


def post_chat_sync(payload: dict, timeout: float = 30) -> httpx.Response:
    """Same as post_chat for the blocking callers (no retry sleep: those callers have their own try/except and degrade quietly)."""
    payload = budget_reasoning(payload)
    cfg = fallback_config()
    response: httpx.Response | None = None
    try:
        response = httpx.post(GROQ_URL, headers=_headers(groq_key() or ""), json=payload, timeout=timeout)
    except (httpx.TransportError, httpx.TimeoutException) as e:
        log.warning("groq request failed: %s", e)
    if response is not None and not should_fall_back(response):
        stats["groq_ok"] += 1
        return response
    stats["groq_failed"] += 1
    if not cfg:
        if response is None:
            raise httpx.ConnectError("The language-model service could not be reached.")
        return response
    log.warning("switching to the fallback language model (groq status: %s)", getattr(response, "status_code", "no answer"))
    try:
        fb = httpx.post(cfg["url"], headers=_headers(cfg["key"]), json=_fallback_payload(payload, cfg), timeout=timeout)
    except (httpx.TransportError, httpx.TimeoutException) as e:
        _note_fallback(False)
        log.warning("fallback language model failed: %s", e)
        if response is None:
            raise
        return response
    _note_fallback(fb.status_code == 200)
    return fb if fb.status_code == 200 or response is None else response


def configured() -> bool:
    """True when at least one provider can be called (used to decide whether a feature that needs the model is available)."""
    return bool(groq_key() or fallback_config())
