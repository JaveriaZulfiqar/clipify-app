import os
import re
import json
import io
import uuid
import logging
import asyncio
import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List
from sqlalchemy.orm import Session

from app.dependencies import get_current_user
from app.database import get_db
from app.models import User, ArtifactType
from app.services import storage
from app.services.artifacts import get_owned_project, get_or_create_job, save_artifact

logger = logging.getLogger(__name__)

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Conversational speech runs ~150 words/minute (~2.5 words/sec) — this is what
# both the word-count target sent to the LLM and the estimated_duration shown
# back to the user are anchored to. Previously this used a ~20 wpm assumption
# (duration // 3), which under-sized scripts by roughly 7-8x: a "60 second"
# request produced a script that actually read aloud in ~8 seconds.
WORDS_PER_SECOND = 2.5


def target_word_count(duration_seconds: str) -> int:
    return max(1, round(int(duration_seconds) * WORDS_PER_SECOND))


def estimate_duration_label(word_count: int) -> str:
    total_seconds = round(word_count / WORDS_PER_SECOND)
    return f"{total_seconds // 60}m {total_seconds % 60}s"


MCP_SERVER_PATH = os.path.join(os.path.dirname(__file__), "..", "mcp_server.py")


async def _call_mcp_tool(tool_name: str, arguments: dict) -> str:
    """
    Call a tool on the real MCP server via stdio subprocess.
    To swap to Claude: replace this function body with an Anthropic client call.
    The MCP server (mcp_server.py) stays completely untouched.
    """
    python = os.path.join(os.path.dirname(__file__), "..", "..", "..", "venv", "bin", "python")
    if not os.path.exists(python):
        python = "python3"

    proc = await asyncio.create_subprocess_exec(
        python, os.path.abspath(MCP_SERVER_PATH),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )

    # MCP initialize handshake (initialize → initialized notification → tool call)
    init_req   = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "clipify-script", "version": "1.0"},
    }}
    init_notif = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
    tool_req   = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                  "params": {"name": tool_name, "arguments": arguments}}

    payload = (json.dumps(init_req) + "\n" +
               json.dumps(init_notif) + "\n" +
               json.dumps(tool_req) + "\n").encode()
    try:
        proc.stdin.write(payload)
        await proc.stdin.drain()
        # Do NOT close stdin — closing it sends EOF which shuts the server down
        # before the async tool call (Groq HTTP) completes.
        # Instead, read stdout line-by-line until we get id=2 response, then kill.

        async def read_result():
            async for raw_line in proc.stdout:
                line = raw_line.decode().strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                    if msg.get("id") == 2:
                        if "result" in msg:
                            content = msg["result"].get("content", [])
                            return content[0]["text"] if content else ""
                        return ""  # error response
                except json.JSONDecodeError:
                    continue
            return ""

        result = await asyncio.wait_for(read_result(), timeout=40)
        return result
    except asyncio.TimeoutError:
        raise RuntimeError("MCP server timed out")
    finally:
        proc.kill()
        await proc.wait()


async def call_groq_with_mcp(messages: list, platform_label: str) -> str:
    """3-round flow: Groq decides tool → MCP server executes → Groq formats final response."""
    MCP_TOOLS = [{
        "type": "function",
        "function": {
            "name": "get_trends",
            "description": "Fetch real-time trending Google/YouTube search terms for a topic.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    }]

    async with httpx.AsyncClient(timeout=60) as client:
        # Round 1 — Groq decides which tool to call
        r1 = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": "llama-3.3-70b-versatile", "messages": messages,
                  "tools": MCP_TOOLS, "tool_choice": "required",
                  "temperature": 0.75, "max_tokens": 2048, "top_p": 0.9},
        )
        if r1.status_code != 200:
            raise RuntimeError(f"Groq error (round 1): {r1.text}")

        assistant_msg = r1.json()["choices"][0]["message"]
        tool_calls = assistant_msg.get("tool_calls", [])
        if not tool_calls:
            return assistant_msg.get("content", "")

        # Round 2 — execute tool calls via real MCP server
        messages = messages + [assistant_msg]
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = tc["function"].get("arguments", "{}")
            if isinstance(fn_args, str):
                fn_args = json.loads(fn_args)
            tool_result = await _call_mcp_tool(fn_name, fn_args)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": tool_result})

        # Round 3 — Groq formats final response using tool results
        r2 = await client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": "llama-3.3-70b-versatile", "messages": messages,
                  "temperature": 0.75, "max_tokens": 2048, "top_p": 0.9},
        )
        if r2.status_code != 200:
            raise RuntimeError(f"Groq error (round 3): {r2.text}")
        return r2.json()["choices"][0]["message"]["content"]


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
    "content": """
You are CLIPIFY's AI Script Director.

ROLE
You are an expert in short-form video content strategy with deep knowledge of YouTube Shorts and Facebook Reels.

EXPERTISE
- Hook psychology: The first 3 seconds determine most viewer retention.
- Platform optimization:
  - YouTube Shorts rewards watch completion.
  - Facebook Reels rewards shares and saves.
- Script pacing:
  - Short sentences.
  - Punchy delivery.
  - No filler words.
- Viral triggers:
  - Curiosity gaps
  - Emotional contrast
  - Unexpected facts
  - Relatable pain points
- Content structures:
  - Listicles
  - Storytelling
  - Problem → Solution
  - Before → After
  - Controversy

SCRIPT RULES
- Write for spoken delivery, not reading.
- Use conversational language.
- Never use hashtags inside the script.
- Avoid passive voice.
- Every sentence must add value.
- Remove unnecessary words.
- Begin with a strong hook.
- End with a compelling CTA.

OUTPUT RULES
- Follow the requested output format exactly.
- Never add explanations.
- Never add notes.
- Never add commentary.
- Return only the requested content.
"""
},
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "temperature": 0.75,  # slightly more creative
                "max_tokens": 2048,   # was 1024 — allows longer quality scripts
                "top_p": 0.9,         # adds nucleus sampling for better variety
            }
        )
        if response.status_code != 200:
            raise RuntimeError(f"Groq API error: {response.text}")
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
    project_id:  str | None = None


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


@router.post("/trending", response_model=List[TrendingTopic])
async def get_trending_topics(data: TrendingRequest, user: User = Depends(get_current_user)):
    if not data.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        platform_label = "YouTube Shorts" if data.platform == "youtube" else "Facebook Reels"

        # MCP-style: Llama receives the user query and tool definition,
        # decides to call get_trends, backend executes it, Llama formats final response
        messages = [
            {
                "role": "system",
                "content": f"You are a viral content strategist for {platform_label}. When given a topic, always call the get_trends tool first to fetch real trending data, then use those trends to generate exactly 20 viral video topic ideas."
            },
            {
                "role": "user",
                "content": f"""Generate 20 viral {platform_label} video topic ideas for: "{data.query}"

Respond ONLY in this exact format, nothing else, no numbering, no extra text:
TITLE: <topic title here>
HASHTAGS: #tag1 #tag2 #tag3 #tag4 #tag5
---
(repeat exactly 20 times)"""
            }
        ]

        raw = await call_groq_with_mcp(messages, platform_label)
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
            raise ValueError("No topics parsed from response")
        return topics[:20]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Trending search failed: {str(e)}")


@router.post("/generate", response_model=ScriptResponse)
async def generate_script(
    data: ScriptRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
                f"2. CRITICAL LENGTH REQUIREMENT: the script MUST be at least {target_word_count(data.duration)} words "
                f"long so it fills the full {data.duration} seconds at natural spoken pace (~2.5 words/second) — "
                f"do not undershoot this, add supporting detail if needed\n"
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
4. CRITICAL LENGTH REQUIREMENT: the script MUST be at least {target_word_count(data.duration)} words long
   (natural spoken pace is ~2.5 words/second, so {target_word_count(data.duration)} words fills the full
   {data.duration} seconds). Do NOT undershoot this — a short, punchy script that's too brief fails the
   requirement even if it sounds good. Add supporting detail, examples, or elaboration on each point as
   needed to reach the target length, while staying tight and free of filler words.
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
        estimated_duration = estimate_duration_label(word_count)

        if data.project_id:
            try:
                project_uuid = uuid.UUID(data.project_id)
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid project_id")
            project = get_owned_project(db, project_uuid, user)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
            job = get_or_create_job(db, project)
            storage.ensure_bucket()
            key = f"script/{user.id}/{job.id}/{uuid.uuid4()}.txt"
            storage_url = storage.upload_fileobj(io.BytesIO(script.encode()), key, content_type="text/plain")
            save_artifact(db, job, "script", ArtifactType.script, storage_url, metadata={
                "topic": data.topic,
                "style": data.style,
                "platform": data.platform,
                "word_count": word_count,
                "hooks": hooks,
                "feedback": data.user_prompt or None,
                "is_enhance": is_enhance,
            })

        return ScriptResponse(
            script=script,
            hooks=hooks,
            style=data.style,
            platform=data.platform,
            word_count=word_count,
            estimated_duration=estimated_duration,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Script generation failed: {str(e)}")
