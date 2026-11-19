"""
Clipify MCP Server  (mcp 2.0 — MCPServer API)
Exposes three tools over stdio transport:
  - get_trends            (PyTrends)
  - get_hashtags          (Groq)
  - get_competitor_topics (Groq)

Called by script.py via asyncio subprocess.
Swap to Claude: change _call_mcp_tool() in script.py — this file stays untouched.
"""

import os
import sys
import asyncio
import httpx
from dotenv import load_dotenv
from mcp.server.mcpserver.server import MCPServer

# Started as a stand-alone script, so make the backend package importable (the language-model helper lives there).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.services import llm_provider  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

mcp = MCPServer("clipify-mcp")


# ── helpers ───────────────────────────────────────────────────────────────────

# Google Trends country targeting — previously hardcoded to "united_states"
# for the daily-trending list and unset (worldwide) for related-queries,
# so results were never actually localized to Clipify's own market.
TRENDS_GEO = os.getenv("TRENDS_GEO", "PK")               # pytrends `geo=` code (ISO 3166-1 alpha-2)
TRENDS_PN = os.getenv("TRENDS_PN", "pakistan")            # pytrends `pn=` name for trending_searches


def _fetch_trends(query: str) -> str:
    try:
        from pytrends.request import TrendReq
        pt = TrendReq(hl="en-US", tz=360, timeout=(10, 25))
        pt.build_payload([query], timeframe="now 7-d", gprop="youtube", geo=TRENDS_GEO)
        related = pt.related_queries()
        terms = []
        if query in related:
            top = related[query].get("top")
            rising = related[query].get("rising")
            if top is not None and not top.empty:
                terms += top["query"].tolist()[:10]
            if rising is not None and not rising.empty:
                terms += rising["query"].tolist()[:10]
        try:
            trending = pt.trending_searches(pn=TRENDS_PN)
            terms += trending[0].tolist()[:10]
        except OSError:
            pass
        return ", ".join(terms) if terms else query
    except Exception:
        return query


async def _groq(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await llm_provider.post_chat(client, {
            "model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 512,
        })
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


# ── tools ─────────────────────────────────────────────────────────────────────

@mcp.tool()
async def get_trends(query: str) -> str:
    """Fetch real-time trending Google/YouTube search terms for a topic."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _fetch_trends, query)


@mcp.tool()
async def get_hashtags(topic: str, platform: str = "youtube") -> str:
    """Generate relevant viral hashtags for a topic and platform."""
    platform_label = "YouTube Shorts" if platform == "youtube" else "Facebook Reels"
    return await _groq(
        f"Generate 15 viral hashtags for a {platform_label} video about: {topic}. "
        "Return only hashtags separated by spaces, no explanation."
    )


@mcp.tool()
async def get_competitor_topics(topic: str) -> str:
    """Generate competitor video angle ideas for a topic."""
    return await _groq(
        f"List 5 unique competitor video angles for the topic: {topic}. "
        "Return a plain numbered list, no explanation."
    )


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    asyncio.run(mcp.run_stdio_async())
