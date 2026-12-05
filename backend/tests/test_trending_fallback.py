"""When the (unofficial) Google Trends tool fails, ideas are still written and marked as not based on live data."""
import asyncio
import json
import pathlib
import sys

import pytest

pytest.importorskip("fastapi")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
script = pytest.importorskip("app.routers.script")
httpx = pytest.importorskip("httpx")


def resp(payload):
    return httpx.Response(200, json=payload)


def fake_post_factory(calls):
    async def fake(client, payload):
        calls.append(payload)
        if len(calls) == 1:   # round 1: the model asks for the tool
            return resp({"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
                {"id": "t1", "type": "function", "function": {"name": "get_trends", "arguments": json.dumps({"query": "space"})}}]}}]})
        return resp({"choices": [{"message": {"content": "TITLE: Why the moon drifts\nHASHTAGS: #a #b\n---"}}]})
    return fake


def run(monkeypatch, tool):
    calls = []
    monkeypatch.setattr(script, "_post_groq", fake_post_factory(calls))
    monkeypatch.setattr(script, "_call_mcp_tool", tool)
    state = {"live": True}
    out = asyncio.run(script.call_groq_with_mcp([{"role": "user", "content": "x"}], "YouTube Shorts", state))
    return out, state, calls


def test_working_tool_keeps_live_true(monkeypatch):
    async def tool(name, args, geo=None):
        return "rising: moon landing"
    out, state, calls = run(monkeypatch, tool)
    assert "moon" in out and state["live"] is True
    assert any(m.get("role") == "tool" and m["content"] == "rising: moon landing" for m in calls[1]["messages"])


def test_tool_exception_is_survived_and_flagged(monkeypatch):
    async def tool(name, args, geo=None):
        raise RuntimeError("MCP server timed out")
    out, state, calls = run(monkeypatch, tool)
    assert "TITLE" in out and state["live"] is False
    assert any(m.get("role") == "tool" and m["content"] == script.NO_TREND_DATA for m in calls[1]["messages"])


def test_empty_tool_result_is_flagged_too(monkeypatch):
    async def tool(name, args, geo=None):
        return "   "
    _, state, _ = run(monkeypatch, tool)
    assert state["live"] is False


def test_state_is_optional(monkeypatch):
    async def tool(name, args, geo=None):
        raise RuntimeError("x")
    calls = []
    monkeypatch.setattr(script, "_post_groq", fake_post_factory(calls))
    monkeypatch.setattr(script, "_call_mcp_tool", tool)
    assert "TITLE" in asyncio.run(script.call_groq_with_mcp([{"role": "user", "content": "x"}], "YouTube Shorts"))
