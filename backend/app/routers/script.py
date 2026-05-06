import os
import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List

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
    topic:    str
    platform: str = "youtube"
    style:    str = "storytelling"
    tone:     str = "casual"
    language: str = "English"
    duration: str = "60"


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


@router.post("/generate", response_model=ScriptResponse)
async def generate_script(data: ScriptRequest):
    if not data.topic.strip():
        raise HTTPException(status_code=400, detail="Topic cannot be empty")

    try:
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
