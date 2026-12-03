"""What each platform allows and where its own buttons sit, so a video is made for the place it will be posted.

Length caps
  YouTube Shorts: up to 3 minutes (the cap since October 2024, confirmed from several current guides).
  Facebook Reels: 90 seconds is used as the cap. Meta's own help page was not reachable when this was written, so treat the number as
  cautious and re-check it before relying on it; it only ever makes a script shorter, never blocks it.

Caption placement
  Both apps draw their own title, channel name and buttons over the bottom of the picture and a column of buttons on the right. The
  margins below keep captions clear of that area. They are layout choices, not measured values: judge them on a real phone.
"""

PLATFORMS = {
    "youtube": {"label": "YouTube Shorts", "max_seconds": 180, "caption_bottom_margin": 480, "caption_side_margin": 60},
    "facebook": {"label": "Facebook Reels", "max_seconds": 90, "caption_bottom_margin": 560, "caption_side_margin": 60},
}
DEFAULT = "youtube"
MIN_SECONDS = 10


def rules(platform: str | None) -> dict:
    return PLATFORMS.get((platform or DEFAULT).lower(), PLATFORMS[DEFAULT])


def clamp_duration(platform: str | None, seconds: int) -> tuple[int, str]:
    """(seconds to use, a plain note for the person or ""). A request longer than the platform allows is shortened to the limit."""
    r = rules(platform)
    if seconds > r["max_seconds"]:
        return r["max_seconds"], f"{r['label']} videos can be at most {r['max_seconds']} seconds, so the script was written for {r['max_seconds']} seconds."
    if seconds < MIN_SECONDS:
        return MIN_SECONDS, f"The shortest video is {MIN_SECONDS} seconds, so the script was written for {MIN_SECONDS} seconds."
    return seconds, ""


def caption_bottom_margin(platform: str | None, default: int) -> int:
    """The bottom caption margin for this platform. Never smaller than the plain default."""
    if platform is None:
        return default
    return max(default, rules(platform)["caption_bottom_margin"])
