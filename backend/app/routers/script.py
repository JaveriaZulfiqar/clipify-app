import os
import re
import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List
from pytrends.request import TrendReq

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


async def call_groq(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            GROQ_URL,
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an expert short-form video script writer who creates viral, engaging scripts for YouTube Shorts and Facebook Reels."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "temperature": 0.7,
                "max_tokens": 1024,
            }
        )
        if response.status_code != 200:
            raise Exception(f"Groq API error: {response.text}")
        data = response.json()
        return data["choices"][0]["message"]["content"]


class ScriptRequest(BaseModel):
    topic:       str
    platform:    str = "youtube"
    style:       str = "storytelling"
    tone:        str = "casual"
    language:    str = "English"
    duration:    str = "60"
    user_prompt: str = ""
    current_script: str = ""


class ScriptResponse(BaseModel):
    script:             str
    hooks:              List[str]
    style:              str
    platform:           str
    word_count:         int
    estimated_duration: str


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "script"}


@router.get("/styles")
def get_styles():
    return {"styles": ["storytelling", "listicle", "news", "cash-cow", "educational", "motivational"]}


class TrendingRequest(BaseModel):
    query:    str
    platform: str = "youtube"


class TrendingTopic(BaseModel):
    title:    str
    hashtags: List[str]


def fetch_google_trends(query: str) -> str:
    try:
        pytrends = TrendReq(hl="en-US", tz=360, timeout=(10, 25))
        # Related queries for the user's topic
        pytrends.build_payload([query], cat=0, timeframe="now 7-d", geo="", gprop="youtube")
        related = pytrends.related_queries()
        terms = []
        if query in related:
            top_df = related[query].get("top")
            rising_df = related[query].get("rising")
            if top_df is not None and not top_df.empty:
                terms += top_df["query"].tolist()[:10]
            if rising_df is not None and not rising_df.empty:
                terms += rising_df["query"].tolist()[:10]
        # Also fetch real-time trending searches
        try:
            trending_df = pytrends.trending_searches(pn="united_states")
            terms += trending_df[0].tolist()[:10]
        except Exception:
            pass
        return ", ".join(terms) if terms else query
    except Exception:
        return query


@router.post("/trending", response_model=List[TrendingTopic])
async def get_trending_topics(data: TrendingRequest):
    if not data.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        import asyncio
        loop = asyncio.get_event_loop()
        trends_context = await loop.run_in_executor(None, fetch_google_trends, data.query)
        platform_label = "YouTube Shorts" if data.platform == "youtube" else "Facebook Reels"
        prompt = f"""You are a viral content strategist for {platform_label}.

These are REAL trending Google search terms related to "{data.query}":
{trends_context}

Using these real trends, generate exactly 20 viral video topic ideas for {platform_label}. Each must be specific, attention-grabbing, and based on the trends above.

Respond ONLY in this exact format, nothing else, no numbering, no extra text:
TITLE: <topic title here>
HASHTAGS: #tag1 #tag2 #tag3 #tag4 #tag5
---
TITLE: <topic title here>
HASHTAGS: #tag1 #tag2 #tag3 #tag4 #tag5
---
(repeat exactly 20 times)"""

        raw = await call_groq(prompt)
        topics: List[TrendingTopic] = []
        for block in raw.split("---"):
            block = block.strip()
            if not block:
                continue
            title_match    = re.search(r"TITLE:\s*(.+)", block)
            hashtags_match = re.search(r"HASHTAGS:\s*(.+)", block)
            if title_match and hashtags_match:
                title    = title_match.group(1).strip()
                hashtags = re.findall(r"#\w+", hashtags_match.group(1))
                if title:
                    topics.append(TrendingTopic(title=title, hashtags=hashtags))
        if not topics:
            raise Exception("No topics parsed from response")
        return topics[:20]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Trending search failed: {str(e)}")


@router.post("/generate", response_model=ScriptResponse)
async def generate_script(data: ScriptRequest):
    if not data.topic.strip():
        raise HTTPException(status_code=400, detail="Topic cannot be empty")

    try:
        is_enhance = bool(data.current_script.strip())

        if is_enhance:
            enhance_instructions = data.user_prompt.strip() or "Improve the script for better engagement and clarity."
            platform_label = "YouTube Shorts" if data.platform == "youtube" else "Facebook Reels"
            prompt = (
                f"You are an expert short-form video script writer.\n\n"
                f"Here is an existing script for a {data.platform} video:\n"
                f"{data.current_script}\n\n"
                f"The user wants you to enhance it with these instructions:\n"
                f"{enhance_instructions}\n\n"
                f"Requirements:\n"
                f"1. Keep the same topic, style ({data.style}), tone ({data.tone}), and platform ({platform_label})\n"
                f"2. Apply the user instructions while keeping it under {data.duration} seconds when read aloud\n"
                f"3. Make it more engaging and shareable\n\n"
                f"Also generate exactly 3 alternative opening hooks.\n\n"
                f"Respond in this EXACT format and nothing else:\n"
                f"SCRIPT:\n[enhanced script here]\n\nHOOK_1:\n[first hook]\n\nHOOK_2:\n[second hook]\n\nHOOK_3:\n[third hook]"
            )
        else:
            prompt = f"""
You are an expert short-form video script writer. Create a script for a {data.platform} video.

Topic: {data.topic}
Style: {data.style}
Tone: {data.tone}
Language: {data.language}
Target Duration: {data.duration} seconds
Platform: {"YouTube Shorts" if data.platform == "youtube" else "Facebook Reels"}

Requirements:
1. Write a complete, engaging script optimized for {data.platform}
2. The script should be {data.tone} in tone
3. Style: {data.style} format
4. Keep it under {data.duration} seconds when read aloud (approximately {int(data.duration)//3} words)
5. Make it attention-grabbing and shareable
{f"6. Additional instructions from user: {data.user_prompt}" if data.user_prompt.strip() else ""}

Also generate exactly 3 alternative opening hooks for this script.

Respond in this EXACT format and nothing else:
SCRIPT:
[your complete script here]

HOOK_1:
[first alternative opening hook]

HOOK_2:
[second alternative opening hook]

HOOK_3:
[third alternative opening hook]
"""

        text = await call_groq(prompt)

        # Extract script
        script_start = text.find("SCRIPT:") + 7
        hook1_start  = text.find("HOOK_1:")
        script = text[script_start:hook1_start].strip()

        # Extract hooks
        hook1_start = text.find("HOOK_1:") + 7
        hook2_start = text.find("HOOK_2:")
        hook1 = text[hook1_start:hook2_start].strip()

        hook2_start = text.find("HOOK_2:") + 7
        hook3_start = text.find("HOOK_3:")
        hook2 = text[hook2_start:hook3_start].strip()

        hook3_start = text.find("HOOK_3:") + 7
        hook3 = text[hook3_start:].strip()

        hooks = [hook1, hook2, hook3]
        word_count = len(script.split())
        estimated_duration = f"{word_count * 3 // 60}m {word_count * 3 % 60}s"

        return ScriptResponse(
            script=script,
            hooks=hooks,
            style=data.style,
            platform=data.platform,
            word_count=word_count,
            estimated_duration=estimated_duration,
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Script generation failed: {str(e)}")
