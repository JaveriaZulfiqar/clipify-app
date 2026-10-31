"""Pulls performance stats for published videos (Module 10) and scores a
script's opening hook — heuristics + a Groq call, following script.py's
existing call_groq pattern rather than a bespoke scoring model.
"""
import asyncio
import os
import re

import httpx

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MAX_ATTEMPTS = 3


async def _post_groq(client: httpx.AsyncClient, payload: dict) -> httpx.Response:
    """POST to Groq with automatic retry on transient token-per-minute rate
    limits — mirrors script.py's helper of the same name. The TPM budget is
    shared org-wide across every Groq call this app makes, so a hook-score
    or suggestions request right after a script generation routinely trips
    it; Groq's 429 response says exactly how many seconds until it clears."""
    response = None
    for attempt in range(GROQ_MAX_ATTEMPTS):
        response = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json=payload,
        )
        if response.status_code != 429:
            return response
        try:
            error = response.json().get("error", {})
        except ValueError:
            error = {}
        if error.get("code") != "rate_limit_exceeded":
            return response
        match = re.search(r"try again in ([\d.]+)s", error.get("message", ""))
        wait_seconds = float(match.group(1)) + 0.5 if match else 2.0
        if attempt < GROQ_MAX_ATTEMPTS - 1:
            await asyncio.sleep(wait_seconds)
    return response

YOUTUBE_ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
YOUTUBE_COMMENTS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"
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
        resp = await _post_groq(client, {
            "model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
            # gpt-oss is a reasoning model — it spends tokens on hidden
            # reasoning before the answer, so a 10-token budget (fine for
            # the old non-reasoning Llama model) left zero room for the
            # actual number and returned empty content every time.
            "max_tokens": 100,
            "reasoning_effort": "low",
        })
    if resp.status_code != 200:
        raise RuntimeError(f"Groq hook-scoring request failed: {resp.text}")
    text = resp.json()["choices"][0]["message"]["content"].strip()
    try:
        return max(0.0, min(100.0, float("".join(c for c in text if c.isdigit() or c == "."))))
    except ValueError:
        return 50.0  # neutral fallback if Groq didn't return a clean number


async def fetch_youtube_top_comments(access_token: str, video_id: str, max_results: int = 20, order: str = "relevance") -> list[str]:
    """Top-level comment text for a video, ranked by relevance — best-effort:
    comments can be disabled, the video can be too new to have any yet, or
    the request can fail for reasons unrelated to the caller (quota, a
    revoked token already caught upstream), so this returns an empty list on
    any non-200 rather than raising. There's no Facebook equivalent here yet
    — reading Page comments needs pages_read_engagement, a scope this app
    doesn't currently request (Facebook publishing itself isn't configured
    in this deployment)."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(YOUTUBE_COMMENTS_URL, headers={"Authorization": f"Bearer {access_token}"}, params={
            "part": "snippet",
            "videoId": video_id,
            "maxResults": min(max(max_results, 1), 100),
            "order": order if order in ("relevance", "time") else "relevance",
            "textFormat": "plainText",
        })
    if resp.status_code != 200:
        return []
    items = resp.json().get("items", [])
    return [it["snippet"]["topLevelComment"]["snippet"]["textDisplay"] for it in items]


async def generate_content_suggestions(video_title: str, topic: str, trend_summary: str, comments: list[str]) -> list[str]:
    """Groq call turning a performance trend + real viewer comments into
    concrete suggestions for the creator's *next* video — the Module 10
    "feed performance back into iterative refinement" loop, surfaced as
    read-and-decide-yourself suggestions rather than an automatic rewrite."""
    comments_block = "\n".join(f"- {c}" for c in comments[:15]) or "(no comments yet, or comments are disabled on this video)"
    prompt = (
        "You are a short-form video growth strategist. Based on the performance trend and viewer "
        "comments below, give 3-5 concise, specific, actionable suggestions for the creator's NEXT "
        "video. Focus on concrete changes — hook style, pacing, topic angles, posting cadence, what "
        "commenters are asking for — not generic advice like 'post consistently' or 'engage with your audience'.\n\n"
        f"Video: \"{video_title}\" (topic: {topic})\n"
        f"Performance trend: {trend_summary}\n"
        f"Viewer comments:\n{comments_block}\n\n"
        "Respond as a plain numbered list, one suggestion per line, no preamble or closing remarks."
    )
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await _post_groq(client, {
            "model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.6,
            "max_tokens": 500,
        })
    if resp.status_code != 200:
        raise RuntimeError(f"Groq suggestion request failed: {resp.text}")
    text = resp.json()["choices"][0]["message"]["content"].strip()
    lines = [re.sub(r"^\s*\d+[.)]\s*", "", line).strip("-• ").strip() for line in text.splitlines()]
    return [line for line in lines if line]
