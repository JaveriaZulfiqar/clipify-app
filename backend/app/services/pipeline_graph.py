"""LangGraph orchestration of the Clipify pipeline with a human review point after every stage (requirements Module 8).

          run_script ─▶ review_script ─▶ run_voice ─▶ review_voice ─▶ run_assembly ─▶ review_assembly ─▶ done
              ▲  ▲___revise (feedback, edited text)  |       ▲___revise___|               ▲___revise (new settings)___|
              └_______________ goto an earlier stage (everything after it is discarded) ________________┘

What it adds over the existing Pipeline page: one graph whose state is checkpointed after every step (Postgres in production), so a run can
be paused at any stage, resumed later even after a restart, sent back to the same stage with new instructions or to an earlier stage without
starting over, and its decisions are kept as a history. What it deliberately does NOT do: it does not re-implement any stage. The three stages are
`runners` (see graph_runners.py), thin adapters over the existing script, voice and assembly code; tests use fakes.
LangGraph re-runs the node that called interrupt() from its start when it resumes, so each stage is split into a `run` node (does the work)
and a `review` node (only decides): the expensive work is never repeated by a resume.
"""
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

STAGES = ["script", "voice", "assembly"]
ACTIONS = ["approve", "revise", "goto", "stop"]


class State(TypedDict, total=False):
    user_id: str
    project_id: str
    settings: dict          # topic, platform, style, tone, language, duration, voice and caption settings, hook_index ...
    outputs: dict           # stage -> what that stage produced (kept only while it is still valid)
    previous: dict          # stage -> the output that was just discarded, so a revision can start from it
    feedback: dict          # stage -> the instruction for the next run of that stage
    overrides: dict         # {"script_text": ...} when the person edited the script by hand
    history: list           # every decision: {stage, action, feedback}
    stage: str
    status: str             # awaiting_review | complete | stopped


def _make_run(stage: str, runners: Any):
    def run(state: State) -> dict:
        state = {"feedback": {}, "previous": {}, "overrides": {}, "outputs": {}, "history": [], **state}   # a stage always sees every field
        out = getattr(runners, stage)(state)
        update: dict = {
            "outputs": {**state.get("outputs", {}), stage: out},
            "feedback": {k: v for k, v in state.get("feedback", {}).items() if k != stage},     # consumed
            "stage": stage, "status": "awaiting_review",
        }
        if stage == "script":
            update["overrides"] = {}
        return update
    run.__name__ = f"run_{stage}"
    return run


def _make_review(stage: str, next_stage: str | None):
    def review(state: State) -> Command:
        decision = interrupt({
            "stage": stage, "output": state["outputs"][stage], "actions": ACTIONS, "stages": STAGES,
            "history": state.get("history", []),
        }) or {}
        action = decision.get("action")
        history = state.get("history", []) + [{"stage": stage, "action": action, "feedback": decision.get("feedback") or ""}]
        settings = {**state.get("settings", {}), **(decision.get("settings") or {})}
        if action == "approve":
            if next_stage:
                return Command(goto=f"run_{next_stage}", update={"history": history, "settings": settings, "stage": next_stage})
            return Command(goto=END, update={"history": history, "settings": settings, "status": "complete"})
        if action == "stop":
            return Command(goto=END, update={"history": history, "status": "stopped"})
        if action in ("revise", "goto"):
            target = stage if action == "revise" else decision.get("goto_stage")
            if target not in STAGES or STAGES.index(target) > STAGES.index(stage):
                target = stage                                             # only the current or an earlier stage can be redone
            outputs = state.get("outputs", {})
            update: dict = {
                "history": history, "settings": settings, "stage": target,
                "outputs": {k: v for k, v in outputs.items() if STAGES.index(k) < STAGES.index(target)},   # everything from target on is stale
                "previous": {**state.get("previous", {}), **{k: v for k, v in outputs.items() if STAGES.index(k) >= STAGES.index(target)}},
                "feedback": {**state.get("feedback", {}), target: decision.get("feedback") or ""},
            }
            if decision.get("script_text") and target == "script":
                update["overrides"] = {"script_text": decision["script_text"]}
            return Command(goto=f"run_{target}", update=update)
        return Command(goto=f"review_{stage}")                              # unknown action: ask again
    review.__name__ = f"review_{stage}"
    return review


def initial_state(user_id: str, project_id: str, settings: dict) -> dict:
    return {"user_id": user_id, "project_id": project_id, "settings": settings, "outputs": {}, "previous": {}, "feedback": {}, "overrides": {}, "history": [],
            "stage": "script", "status": "awaiting_review"}


def build_graph(runners: Any, checkpointer: Any):
    g = StateGraph(State)
    for i, stage in enumerate(STAGES):
        g.add_node(f"run_{stage}", _make_run(stage, runners))
        g.add_node(f"review_{stage}", _make_review(stage, STAGES[i + 1] if i + 1 < len(STAGES) else None))
        g.add_edge(f"run_{stage}", f"review_{stage}")
    g.add_edge(START, "run_script")
    return g.compile(checkpointer=checkpointer)


def summarise(result: dict, graph: Any, config: dict) -> dict:
    """What the API returns after start / resume: the pending review (if any) or the final status."""
    pending = (result or {}).get("__interrupt__")
    snap = graph.get_state(config).values or {}
    base = {"stage": snap.get("stage"), "history": snap.get("history", []), "settings": snap.get("settings", {})}
    if pending:
        value = pending[0].value
        return {**base, "status": "awaiting_review", "stage": value["stage"], "output": value["output"], "actions": value["actions"], "stages": value["stages"]}
    return {**base, "status": snap.get("status", "complete"), "outputs": snap.get("outputs", {})}
