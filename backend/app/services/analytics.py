"""Pulls performance stats for published videos (Module 10) and scores a
script's opening hook — heuristics + a Groq call, following script.py's
existing call_groq pattern rather than a bespoke scoring model.
"""
import asyncio
import os
import re

import httpx

from app.services import llm_provider

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


async def _post_groq(client: httpx.AsyncClient, payload: dict) -> httpx.Response:
    """Chat completion through services/llm_provider (Groq, then the second provider if Groq is exhausted)."""
    return await llm_provider.post_chat(client, payload)


YOUTUBE_ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
YOUTUBE_COMMENTS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"
GRAPH_API_VERSION = "v21.0"


YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def parse_video_statistics(payload: dict) -> dict | None:
    """views / likes / comments from a YouTube Data API `videos.list?part=statistics` reply, or None when the video is not in it
    (deleted, private, or the id is wrong). A hidden like count comes back as None, not 0, so it is not shown as "no likes"."""
    items = payload.get("items") or []
    if not items:
        return None
    st = items[0].get("statistics") or {}

    def num(key: str):
        try:
            return int(st[key])
        except (KeyError, TypeError, ValueError):
            return None
    return {"views": num("viewCount"), "likes": num("likeCount"), "comments": num("commentCount")}


async def pull_youtube_stats(access_token: str, video_id: str) -> dict:
    """Current view / like / comment counts for one video.

    The counters come from the YouTube Data API (`videos.list`, the same numbers YouTube shows under the video, available within
    minutes). The YouTube Analytics API is only asked for the extras (shares, watch time): it reports a day or two late, so on its
    own a new video showed no numbers at all."""
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(YOUTUBE_VIDEOS_URL, headers=headers, params={"part": "statistics", "id": video_id})
        if resp.status_code != 200:
            raise RuntimeError(f"YouTube statistics request failed ({resp.status_code}): {resp.text[:300]}")
        counts = parse_video_statistics(resp.json())
        if counts is None:
            raise RuntimeError("YouTube does not list this video (deleted or private?).")
        shares, watch_seconds = 0, 0.0
        try:
            extra = await client.get(YOUTUBE_ANALYTICS_URL, headers=headers, params={
                "ids": "channel==MINE", "startDate": "2020-01-01", "endDate": "2100-01-01",
                "metrics": "shares,estimatedMinutesWatched", "filters": f"video=={video_id}",
            })
            rows = extra.json().get("rows") if extra.status_code == 200 else None
            if rows:
                shares, watch_seconds = int(rows[0][0]), float(rows[0][1]) * 60
        except Exception:  # noqa: BLE001 - the extras are optional; the counters above are what matter
            pass
    return {**counts, "shares": shares, "watch_time_seconds": watch_seconds}


def _facebook_metric_value(item: dict):
    """One insights row -> its number or dict. Meta returns either values[0].value or total_value.value, depending on the metric."""
    if item.get("values"):
        return item["values"][0].get("value")
    return (item.get("total_value") or {}).get("value")


# Reel metrics are asked for ONE AT A TIME because Meta retires metric names without notice: a single rejected name must not
# blank the others. Each row: (field we fill, metric names to try in order).
FACEBOOK_METRICS = (
    ("views", ("blue_reels_play_count", "post_video_views")),
    ("watch_ms", ("post_video_avg_time_watched",)),
    ("reactions", ("post_video_likes_by_reaction_type",)),
    ("social", ("post_video_social_actions",)),
)


async def pull_facebook_stats(video_id: str, page_access_token: str) -> dict:
    """Numbers for one Reel. Needs the read_insights permission (views, watch time, shares) and pages_read_engagement /
    pages_read_user_content (likes and comments). Anything Facebook refuses is left as None, never as 0, because 0 would
    claim 'nobody watched'. If Facebook refuses everything, the error says which permission is missing."""
    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{video_id}"
    errors: list[str] = []
    got: dict = {}
    async with httpx.AsyncClient(timeout=20) as client:
        node = await client.get(base, params={
            "fields": "likes.summary(true).limit(0),comments.summary(true).limit(0)", "access_token": page_access_token})
        if node.status_code == 200:
            body = node.json()
            got["likes"] = (body.get("likes") or {}).get("summary", {}).get("total_count")
            got["comments"] = (body.get("comments") or {}).get("summary", {}).get("total_count")
        else:
            errors.append(f"counts: {node.text[:160]}")
        for field, names in FACEBOOK_METRICS:
            for name in names:
                r = await client.get(f"{base}/video_insights", params={"metric": name, "access_token": page_access_token})
                if r.status_code == 200 and r.json().get("data"):
                    got[field] = _facebook_metric_value(r.json()["data"][0])
                    break
                errors.append(f"{name}: {r.text[:120]}")
    if not got:
        raise RuntimeError("Facebook refused every stats request (reconnect Facebook so it can ask for read_insights and "
                           "pages_read_user_content): " + " | ".join(errors)[:400])
    reactions = got.get("reactions")
    likes = sum(reactions.values()) if isinstance(reactions, dict) and reactions else got.get("likes")
    social = got.get("social") if isinstance(got.get("social"), dict) else {}
    watch_ms = got.get("watch_ms")
    return {
        "views": got.get("views"), "likes": likes,
        "comments": got.get("comments") if got.get("comments") is not None else social.get("COMMENT"),
        "shares": social.get("SHARE"),
        "watch_time_seconds": (watch_ms / 1000) if isinstance(watch_ms, (int, float)) else None,
        "missing": errors,
    }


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


async def fetch_facebook_comments(page_access_token: str, video_id: str, max_results: int = 20) -> list[str]:
    """Newest comment texts on a Reel. Needs pages_read_user_content; best-effort like the YouTube reader: any refusal gives an empty
    list so the analysis can still rest on the numbers."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"https://graph.facebook.com/{GRAPH_API_VERSION}/{video_id}/comments", params={
                "fields": "message", "order": "reverse_chronological", "limit": min(max(max_results, 1), 100),
                "access_token": page_access_token})
    except httpx.HTTPError:
        return []
    if resp.status_code != 200:
        return []
    return [c["message"].strip() for c in resp.json().get("data", []) if (c.get("message") or "").strip()]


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
