"""Turns a language-model service failure into something a person can act on.

The free Groq tier has a daily token quota. When it runs out every script, hook and idea request fails; the raw error (a JSON blob naming an
organisation id) used to be shown as a 500 "Script generation failed". It is now a 429 with the wait time.
"""
import re

from fastapi import HTTPException


def groq_wait_minutes(text: str) -> int | None:
    """Minutes until the quota frees up, if the error is a rate limit; None if it is a different error."""
    t = text or ""
    if "rate_limit_exceeded" not in t and "Rate limit reached" not in t:
        return None
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", t)
    if not m or not any(m.groups()):
        return 5
    hours, minutes, seconds = int(m.group(1) or 0), int(m.group(2) or 0), float(m.group(3) or 0)
    return max(1, int(hours * 60 + minutes + (1 if seconds > 0 else 0)))


def as_http_error(exc: Exception, what: str) -> HTTPException:
    """`what` is e.g. "Script generation". A rate limit becomes 429 with the wait; anything else stays a 500 with the original message."""
    wait = groq_wait_minutes(str(exc))
    if wait is not None:
        return HTTPException(status_code=429, detail=f"The free AI quota for today is used up. {what} will work again in about {wait} minutes.",
                             headers={"Retry-After": str(wait * 60)})
    return HTTPException(status_code=500, detail=f"{what} failed: {str(exc)[:400]}")
