from datetime import datetime, timedelta, timezone

from app.services.publish_features import build_features, first_sentence


def test_first_sentence_skips_directions_and_headings():
    script = "\n# Script\n[pause]\n(music rises)\nYou have been sleeping wrong. Here is why it matters.\nSecond line."
    assert first_sentence(script) == "You have been sleeping wrong."


def test_first_sentence_none_for_empty_script():
    assert first_sentence("") is None
    assert first_sentence("[pause]\n\n") is None


def test_build_features_uses_utc_hour_and_weekday_of_the_scheduled_time():
    when = datetime(2026, 12, 7, 15, 30, tzinfo=timezone(timedelta(hours=5)))   # 10:30 UTC, a Monday
    f = build_features("Why sleep matters", 42.5, {"source": "frame", "technical": 71.234, "relevance": 88, "recommended": True}, "Hook line. More.", when)
    assert (f["hour_utc"], f["weekday_utc"]) == (10, 0)
    assert f["duration_s"] == 42.5 and f["title_words"] == 3 and f["title_chars"] == 17
    assert f["thumbnail_technical"] == 71.234 and f["thumbnail_relevance"] == 88.0
    assert f["thumbnail_was_recommended"] is True and f["thumbnail_manual_pick"] is False
    assert f["opening_line"] == "Hook line."


def test_build_features_marks_future_times_as_scheduled_and_tolerates_missing_inputs():
    soon = datetime.now(timezone.utc) + timedelta(days=1)
    assert build_features("t", None, None, None, soon)["scheduled"] is True
    now = build_features("t", None, None, None, datetime.now(timezone.utc))
    assert now["scheduled"] is False
    assert now["duration_s"] is None and now["thumbnail_relevance"] is None and now["opening_line"] is None
    assert build_features("t", None, {"relevance": "bad"}, None, None)["thumbnail_relevance"] is None
