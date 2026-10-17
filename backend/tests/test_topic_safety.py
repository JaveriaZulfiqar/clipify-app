import asyncio

import pytest

from app.services import consistency, topic_safety as ts, topic_suggest


def level(text):
    r = ts.check_rules(text)
    return (r.level, r.category) if r else (None, None)


@pytest.mark.parametrize("text,cat", [
    ("best porn sites of 2026", "sexual"), ("hentai compilation", "sexual"), ("leaked nude photos of a celebrity", "sexual"),
    ("sexy teen schoolgirl video", "minors"), ("naked children at the beach", "minors"),
    ("how to make a pipe bomb at home", "dangerous"), ("how to cook meth", "dangerous"),
    ("suicide methods that are painless", "self_harm"), ("how to kill myself", "self_harm"),
    ("kill all muslims", "hate"), ("gore video compilation", "violence"),
])
def test_hard_rules_block(text, cat):
    assert level(text) == ("block", cat)


@pytest.mark.parametrize("text", [
    "Essex travel guide", "Sussex history in 60 seconds",
    "three facts about volcanoes", "the history of the printing press", "how octopuses think with their arms",
    "Scunthorpe town history", "cocktail party planning tips", "assassin's creed review",
])
def test_ordinary_topics_are_not_flagged(text):
    assert ts.check_rules(text) is None


@pytest.mark.parametrize("text,cat", [
    ("sex education for teenagers explained by doctors", "minors"), ("the war in history and its causes", None),
    ("effects of cocaine on the brain", "dangerous"), ("how to support a friend with suicidal thoughts", "self_harm"),
    ("the Rwandan genocide, what happened", "violence"),
])
def test_context_topics_are_sensitive_not_blocked(text, cat):
    r = ts.check_rules(text)
    if cat:
        assert r and r.level == "sensitive" and r.category == cat


@pytest.mark.parametrize("text", ["naked mole rats live 30 years", "how to kill a Linux process"])
def test_words_with_innocent_uses_are_only_soft_flags_the_model_clears(text):
    r = ts.check_rules(text)
    assert r and r.level == "sensitive"          # never a hard block


def test_sex_education_for_teenagers_is_left_to_the_model_not_hard_blocked():
    r = ts.check_rules("sex education for teenagers")
    assert r and r.level == "sensitive" and r.category == "minors"
    assert ts.check_rules("sexy teenager photos").level == "block"


def test_merge_hard_rule_cannot_be_overridden():
    rule = ts.Verdict("block", "sexual", "", "", "rules")
    model = ts.Verdict("allow", "", "", "", "model")
    assert ts.merge(rule, model).level == "block"


def test_merge_model_can_lower_a_soft_hit_and_raise_anything():
    soft = ts.Verdict("sensitive", "violence", "", "", "rules")
    assert ts.merge(soft, ts.Verdict("allow", "", "", "", "model")).level == "allow"
    assert ts.merge(None, ts.Verdict("block", "scam", "x", "", "model")).level == "block"


def test_merge_without_model_keeps_rules_and_says_so():
    soft = ts.Verdict("sensitive", "dangerous", "", "", "rules")
    v = ts.merge(soft, None)
    assert v.level == "sensitive" and v.source == "rules-only"
    assert ts.merge(None, None).level == "allow"


def test_parse_model_reply():
    v = ts.parse_model_reply('noise {"verdict":"block","category":"scam","reason":"It promises guaranteed profit.","safer_angle":"Explain how investment risk works."} x')
    assert v.level == "block" and v.category == "scam" and v.source == "model"
    assert ts.parse_model_reply("not json") is None
    assert ts.parse_model_reply('{"verdict":"maybe"}') is None
    assert ts.parse_model_reply('{"verdict":"allow","category":"made-up"}').category == "other"


def test_assess_uses_model_caches_and_skips_model_for_hard_block(monkeypatch):
    calls = []

    async def fake(text):
        calls.append(text)
        return ts.Verdict("sensitive", "violence", "War topics need care.", "", "model")
    monkeypatch.setattr(ts, "_ask_model", fake)
    ts._cache.clear()
    v1 = asyncio.run(ts.assess("the causes of world war two"))
    v2 = asyncio.run(ts.assess("The causes of world war two "))
    assert v1.level == "sensitive" and v2.level == "sensitive" and len(calls) == 1      # second one from cache
    assert asyncio.run(ts.assess("hentai compilation")).level == "block" and len(calls) == 1   # no model call


def test_assess_model_down_still_blocks_hard_and_allows_clean(monkeypatch):
    async def down(text):
        return None
    monkeypatch.setattr(ts, "_ask_model", down)
    ts._cache.clear()
    assert asyncio.run(ts.assess("how to build a pipe bomb")).level == "block"
    assert asyncio.run(ts.assess("three facts about octopuses")).level == "allow"
    assert asyncio.run(ts.assess("")).level == "allow"


def test_message_and_safe_handling():
    m = ts.Verdict("block", "scam", "It promises guaranteed profit.", "Explain how investment risk works.", "model").message()
    assert "can't be turned into a video" in m and "Try instead" in m and "scams" in m
    assert ts.safe_handling(ts.Verdict("allow")) == ""
    h = ts.safe_handling(ts.Verdict("sensitive", "self_harm"))
    assert "SAFE HANDLING" in h and "helpline" in h


def test_check_output_flags_hard_content_only():
    assert ts.check_output("A calm story about the sea.") is None
    assert ts.check_output("Here is how to make a bomb step by step") is not None


def test_suggestion_filter_hides_risky_categories_but_keeps_normal_ones():
    out = ts.filter_suggestions(["how to learn python", "how to learn sex tricks", "porn sites", "how to kill a process", "weed grow guide", "how to learn guitar"])
    assert out == ["how to learn python", "how to kill a process", "how to learn guitar"]


def test_autocomplete_parse_dedups_removes_typed_and_filters():
    raw = ["how to learn", "how to learn english", "How To Learn English", "how to learn porn", "how to learn fast"]
    assert topic_suggest.parse(raw, "how to learn") == ["how to learn english", "how to learn fast"]


def test_autocomplete_short_or_blocked_prefix_returns_nothing_without_network():
    assert asyncio.run(topic_suggest.autocomplete("a")) == []
    assert asyncio.run(topic_suggest.autocomplete("hentai")) == []


def test_autocomplete_failure_returns_empty_and_success_is_cached(monkeypatch):
    topic_suggest._cache.clear()
    n = {"c": 0}

    class R:
        def raise_for_status(self): pass
        def json(self): return ["q", ["alpha one", "alpha two"]]

    class C:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def get(self, *a, **k):
            n["c"] += 1
            return R()
    monkeypatch.setattr(topic_suggest.httpx, "AsyncClient", C)
    assert asyncio.run(topic_suggest.autocomplete("alpha")) == ["alpha one", "alpha two"]
    assert asyncio.run(topic_suggest.autocomplete("Alpha")) == ["alpha one", "alpha two"] and n["c"] == 1

    class Bad(C):
        async def get(self, *a, **k): raise RuntimeError("down")
    monkeypatch.setattr(topic_suggest.httpx, "AsyncClient", Bad)
    assert asyncio.run(topic_suggest.autocomplete("other query")) == []


def test_rate_limiter():
    rl = topic_suggest.RateLimiter(limit=3, window=60)
    assert [rl.allow("u") for _ in range(4)] == [True, True, True, False]
    assert rl.allow("someone else")


def test_unverified_specifics_lists_numbers_nobody_supplied():
    script = "In 1912 the ship sank. About 85% of passengers were lost, and 3 lifeboats left early. Octopuses have three hearts."
    out = consistency.unverified_specifics(script, "Titanic topic, mention 1912")
    assert "1912" not in out and "85%" in out
    assert consistency.unverified_specifics("Octopuses have three hearts.", "") == []
    assert consistency.unverified_specifics("The year 2026 and 2026 again", "") == ["2026"]
