import pytest

from app.services import clip_rerank as cr, stock_footage as sf


def C(*ids):
    return [{"id": i, "link": f"u{i}", "image": f"p{i}"} for i in ids]


def test_prefer_unused_orders_fresh_clips_first_and_keeps_used_as_last_resort():
    out = sf.prefer_unused(C("a", "b", "c", "d"), skip={"b"}, avoid={"a"})
    assert [c["id"] for c in out] == ["c", "d", "a"]
    assert sf.prefer_unused(C("a"), skip=set(), avoid={"a"})[0]["id"] == "a"     # a repeat beats nothing
    assert sf.prefer_unused(C("a"), skip={"a"}, avoid=set()) == []                # an explicit skip is never used


def test_order_by_scores_puts_best_first_and_keeps_unscored_after():
    out = cr.order_by_scores(C("a", "b", "c", "d"), {"a": 0.2, "c": 0.3, "d": 0.1})
    assert [c["id"] for c in out] == ["c", "a", "d", "b"]


def test_rerank_is_off_by_default(monkeypatch):
    monkeypatch.delenv("FOOTAGE_RERANK", raising=False)
    cands = C("a", "b")
    assert cr.rerank("text", cands) is cands


def test_rerank_uses_scores_when_enabled_and_falls_back_on_any_error(monkeypatch):
    monkeypatch.setenv("FOOTAGE_RERANK", "clip")
    monkeypatch.setattr(cr, "_unavailable", False)
    monkeypatch.setattr(cr, "_scores", lambda text, c: {"a": 0.1, "b": 0.5, "c": 0.3})
    assert [c["id"] for c in cr.rerank("a sentence", C("a", "b", "c"))] == ["b", "c", "a"]

    def boom(text, c):
        raise RuntimeError("download failed")
    monkeypatch.setattr(cr, "_scores", boom)
    cands = C("a", "b", "c")
    assert cr.rerank("a sentence", cands) == cands


def test_rerank_missing_torch_disables_itself_without_breaking(monkeypatch):
    monkeypatch.setenv("FOOTAGE_RERANK", "clip")
    monkeypatch.setattr(cr, "_unavailable", False)

    def no_torch(text, c):
        raise ImportError("No module named 'torch'")
    monkeypatch.setattr(cr, "_scores", no_torch)
    cands = C("a", "b")
    assert cr.rerank("sentence", cands) == cands
    assert cr.enabled() is False
    monkeypatch.setattr(cr, "_unavailable", False)
