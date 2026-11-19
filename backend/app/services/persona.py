"""Narrator persona: one short line saying who is speaking ("a friendly science teacher"). Stored per connected channel, with a default.

The line goes into the script prompt inside <persona> tags and is described there as data. Cleaning it here means a person cannot close
the tag early and write instructions after it.
"""
import re

MAX_LENGTH = 120   # what the page allows; the prompt builder cuts at 200 as a second guard


def clean(text: str | None) -> str:
    t = re.sub(r"[<>]", " ", text or "")
    t = re.sub(r"[\x00-\x1f\x7f]", " ", t)
    return " ".join(t.split())[:MAX_LENGTH]


def effective(channel_persona: str | None, default_persona: str | None) -> str:
    """The channel's own line wins; the account default is used when the channel has none."""
    return clean(channel_persona) or clean(default_persona)
