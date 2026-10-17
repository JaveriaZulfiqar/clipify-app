import pytest

pytest.importorskip("langgraph")
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from app.services import pipeline_graph as pg  # noqa: E402


class Fake:
    """Stands in for the real script / voice / assembly code and records what it was asked to do."""
    def __init__(self):
        self.calls = []

    def script(self, state):
        self.calls.append(("script", state["feedback"].get("script", ""), (state.get("previous", {}).get("script") or {}).get("script"), state.get("overrides", {}).get("script_text")))
        text = state.get("overrides", {}).get("script_text") or f"script v{sum(1 for c in self.calls if c[0] == 'script')}"
        return {"script": text, "hooks": ["h1", "h2", "h3"]}

    def voice(self, state):
        self.calls.append(("voice", state["feedback"].get("voice", ""), state["settings"].get("tone")))
        return {"audio": f"voice for [{state['outputs']['script']['script']}]"}

    def assembly(self, state):
        self.calls.append(("assembly", state["feedback"].get("assembly", ""), state["settings"].get("caption_style")))
        return {"job_id": "job-1"}


def start(fake=None, saver=None, thread="t1"):
    fake = fake or Fake()
    saver = saver or InMemorySaver()
    graph = pg.build_graph(fake, saver)
    cfg = {"configurable": {"thread_id": thread}}
    first = graph.invoke({"user_id": "u1", "project_id": "p1", "settings": {"topic": "octopus", "tone": "casual"}, "outputs": {}, "history": []}, cfg)
    return fake, saver, graph, cfg, first


def resume(graph, cfg, **decision):
    return graph.invoke(Command(resume=decision), cfg)


def test_runs_one_stage_then_waits_for_the_person():
    fake, _, graph, cfg, first = start()
    s = pg.summarise(first, graph, cfg)
    assert s["status"] == "awaiting_review" and s["stage"] == "script" and s["output"]["script"] == "script v1"
    assert [c[0] for c in fake.calls] == ["script"]                  # nothing ran past the first review


def test_approve_walks_through_all_stages_and_completes():
    fake, _, graph, cfg, _ = start()
    r = resume(graph, cfg, action="approve")
    assert pg.summarise(r, graph, cfg)["stage"] == "voice"
    r = resume(graph, cfg, action="approve")
    assert pg.summarise(r, graph, cfg)["stage"] == "assembly"
    r = resume(graph, cfg, action="approve")
    s = pg.summarise(r, graph, cfg)
    assert s["status"] == "complete" and set(s["outputs"]) == {"script", "voice", "assembly"}
    assert [h["action"] for h in s["history"]] == ["approve", "approve", "approve"]


def test_revise_reruns_the_same_stage_with_the_feedback_and_the_previous_output():
    fake, _, graph, cfg, _ = start()
    r = resume(graph, cfg, action="revise", feedback="make the hook punchier")
    s = pg.summarise(r, graph, cfg)
    assert s["stage"] == "script" and s["output"]["script"] == "script v2"
    assert fake.calls[1] == ("script", "make the hook punchier", "script v1", None)
    assert [c[0] for c in fake.calls] == ["script", "script"]        # voice was not started


def test_a_hand_edited_script_is_used_as_is():
    fake, _, graph, cfg, _ = start()
    r = resume(graph, cfg, action="revise", script_text="My own edited script.")
    assert pg.summarise(r, graph, cfg)["output"]["script"] == "My own edited script."
    r = resume(graph, cfg, action="approve")
    assert "My own edited script." in pg.summarise(r, graph, cfg)["output"]["audio"]


def test_goto_an_earlier_stage_discards_everything_after_it():
    fake, _, graph, cfg, _ = start()
    resume(graph, cfg, action="approve")                              # now reviewing voice
    resume(graph, cfg, action="approve")                              # now reviewing assembly
    r = resume(graph, cfg, action="goto", goto_stage="script", feedback="different angle")
    s = pg.summarise(r, graph, cfg)
    assert s["stage"] == "script" and s["output"]["script"] == "script v2"
    state = graph.get_state(cfg).values
    assert set(state["outputs"]) == {"script"}                        # voice and assembly outputs are stale and gone
    assert state["previous"]["voice"] and state["previous"]["assembly"]


def test_settings_can_change_at_a_review_for_the_next_run():
    fake, _, graph, cfg, _ = start()
    resume(graph, cfg, action="approve", settings={"tone": "energetic"})
    assert fake.calls[1] == ("voice", "", "energetic")
    resume(graph, cfg, action="approve", settings={"caption_style": "classic"})
    assert fake.calls[2] == ("assembly", "", "classic")


def test_going_forward_with_goto_is_not_allowed_and_falls_back_to_the_current_stage():
    fake, _, graph, cfg, _ = start()
    r = resume(graph, cfg, action="goto", goto_stage="assembly")
    assert pg.summarise(r, graph, cfg)["stage"] == "script"


def test_stop_ends_the_run_and_keeps_the_history():
    fake, _, graph, cfg, _ = start()
    r = resume(graph, cfg, action="stop")
    s = pg.summarise(r, graph, cfg)
    assert s["status"] == "stopped" and s["history"][-1]["action"] == "stop"


def test_unknown_action_just_asks_again():
    fake, _, graph, cfg, _ = start()
    r = resume(graph, cfg, action="dance")
    s = pg.summarise(r, graph, cfg)
    assert s["status"] == "awaiting_review" and s["stage"] == "script" and len(fake.calls) == 1


def test_a_new_graph_instance_resumes_from_the_saved_checkpoint():
    """The restart case: the process is gone, the checkpoint (here in memory, in production in Postgres) is not."""
    fake, saver, graph, cfg, _ = start()
    resume(graph, cfg, action="approve")
    fake2 = Fake()
    graph2 = pg.build_graph(fake2, saver)
    snap = graph2.get_state(cfg)
    assert snap.values["stage"] == "voice" and snap.next
    r = graph2.invoke(Command(resume={"action": "approve"}), cfg)
    assert pg.summarise(r, graph2, cfg)["stage"] == "assembly"
    assert [c[0] for c in fake2.calls] == ["assembly"]                # earlier stages were not repeated


def test_two_runs_do_not_share_state():
    fake, saver, graph, cfg, _ = start(thread="a")
    cfg_b = {"configurable": {"thread_id": "b"}}
    graph.invoke({"user_id": "u2", "project_id": "p2", "settings": {"topic": "x"}, "outputs": {}, "history": []}, cfg_b)
    assert graph.get_state(cfg).values["user_id"] == "u1" and graph.get_state(cfg_b).values["user_id"] == "u2"
