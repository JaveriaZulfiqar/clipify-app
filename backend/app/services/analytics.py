"""Pulls performance stats for published videos (Module 10) and scores a
script's opening hook — heuristics + a Groq call, following script.py's
existing call_groq pattern rather than a bespoke scoring model.
"""
import os

import httpx

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

YOUTUBE_ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
GRAPH_API_VERSION = "v21.0"


async def pull_youtube_stats(access_token: str, video_id: str) -> dict:
    """Lifetime-to-date view/engagement stats for one video via the YouTube
    Analytics API (requires the yt-analytics.readonly scope)."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(YOUTUBE_ANALYTICS_URL, headers={"Authorization": f"Bearer {access_token}"}, params={
            "ids": "channel==MINE",
            "startDate": "2020-01-01",
            "endDate": "2100-01-01",
            "metrics": "views,likes,comments,shares,estimatedMinutesWatched",
            "filters": f"video=={video_id}",
        })
    if resp.status_code != 200:
        raise RuntimeError(f"YouTube Analytics request failed: {resp.text}")
    rows = resp.json().get("rows")
    if not rows:
        return {"views": 0, "likes": 0, "comments": 0, "shares": 0, "watch_time_seconds": 0.0}
    views, likes, comments, shares, minutes_watched = rows[0]
    return {
        "views": views, "likes": likes, "comments": comments, "shares": shares,
        "watch_time_seconds": float(minutes_watched) * 60,
    }


async def pull_facebook_stats(video_id: str, page_access_token: str) -> dict:
    """View/engagement stats for one Reel via Graph API video insights
    (requires the read_insights permission on the connected Page)."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"https://graph.facebook.com/{GRAPH_API_VERSION}/{video_id}/video_insights",
            params={
                "metric": "post_video_views,post_video_likes_by_reaction_type,post_video_avg_time_watched",
                "access_token": page_access_token,
            },
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Facebook video insights request failed: {resp.text}")
    data = {d["name"]: d["values"][0]["value"] for d in resp.json().get("data", [])}
    views = data.get("post_video_views", 0)
    likes_by_type = data.get("post_video_likes_by_reaction_type", {})
    likes = sum(likes_by_type.values()) if isinstance(likes_by_type, dict) else 0
    avg_watch_ms = data.get("post_video_avg_time_watched", 0)
    return {"views": views, "likes": likes, "comments": 0, "shares": 0, "watch_time_seconds": avg_watch_ms / 1000}


async def score_hook_strength(hook_text: str, topic: str) -> float:
    """Groq-scored 0-100 rating of how likely the opening hook is to stop a
    scroll — a heuristic signal for Module 8/10's feedback loop, not a
    guarantee of real performance."""
    prompt = (
        f"You are a short-form video retention expert. Rate how strong this opening hook is at "
        f"stopping a scroll and holding attention for the first 3 seconds, on a scale of 0-100.\n\n"
        f"Topic: {topic}\n"
        f"Hook: \"{hook_text}\"\n\n"
        f"Consider: curiosity gap, emotional pull, specificity, pacing. "
        f"Respond with ONLY a number from 0 to 100, nothing else."
    )
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "max_tokens": 10,
            },
        )
    if resp.status_code != 200:
        raise RuntimeError(f"Groq hook-scoring request failed: {resp.text}")
    text = resp.json()["choices"][0]["message"]["content"].strip()
    try:
        return max(0.0, min(100.0, float("".join(c for c in text if c.isdigit() or c == "."))))
    except ValueError:
        return 50.0  # neutral fallback if Groq didn't return a clean number
