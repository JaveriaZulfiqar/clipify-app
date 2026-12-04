from datetime import datetime, timedelta, timezone

from app.services import prediction_check as pc

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
FEAT = {"duration_s": 40, "hour_utc": 14, "weekday_utc": 2}


def row(i, views, hours_old, title="t", features=FEAT):
    return {"id": i, "title": title, "platform": "youtube", "published_at": NOW - timedelta(hours=hours_old),
            "views": views, "features": features}


def predictor_always(bucket):
    return lambda title, dur, hour, wd: {"available": True, "bucket": bucket, "factor_vs_usual": 1.0}


def test_no_peers_means_no_verdict():
    r = pc.compare([row(1, 500, 100), row(2, 50, 100)], NOW, predictor_always("near"))
    assert [i["status"] for i in r["rows"]] == ["waiting_for_peers"] * 2
    assert r["summary"]["compared"] == 0 and "at least 3" in r["summary"]["note"]


def test_young_video_is_too_early_and_not_counted_as_a_peer():
    rows = [row(1, 100, 100), row(2, 100, 100), row(3, 100, 100), row(4, 5, 10)]
    r = pc.compare(rows, NOW, predictor_always("near"))
    assert r["rows"][3]["status"] == "too_early"
    assert r["summary"]["usual_views"] == 100


def test_match_and_miss_against_the_persons_own_median():
    rows = [row(1, 100, 100), row(2, 100, 100), row(3, 100, 100), row(4, 1000, 100), row(5, 10, 100)]
    r = pc.compare(rows, NOW, predictor_always("near"))
    by = {i["publish_job_id"]: i for i in r["rows"]}
    assert by["1"]["actual"] == "near" and by["1"]["status"] == "matched"
    assert by["4"]["actual"] == "above" and by["4"]["status"] == "missed"
    assert by["5"]["actual"] == "below" and by["5"]["status"] == "missed"
    assert r["summary"]["compared"] == 5 and r["summary"]["agreed"] == 3


def test_rate_only_after_enough_videos():
    few = pc.compare([row(i, 100, 100) for i in range(1, 5)], NOW, predictor_always("near"))
    assert few["summary"]["rate"] is None and "too few" in few["summary"]["note"]
    many = pc.compare([row(i, 100, 100) for i in range(1, 10)], NOW, predictor_always("near"))
    assert many["summary"]["rate"] == 1.0 and "guessing" in many["summary"]["note"]


def test_missing_inputs_or_model_are_reported_not_hidden():
    r = pc.compare([row(1, 100, 100, features=None)], NOW, predictor_always("near"))
    assert r["rows"][0]["status"] == "no_prediction"
    r2 = pc.compare([row(1, 100, 100)], NOW, lambda *a: {"available": False})
    assert r2["rows"][0]["status"] == "no_prediction"
    r3 = pc.compare([row(1, None, 100)], NOW, predictor_always("near"))
    assert r3["rows"][0]["status"] == "no_numbers"


def test_predictor_errors_do_not_break_the_page():
    def boom(*a):
        raise RuntimeError("x")
    assert pc.compare([row(1, 100, 100)], NOW, boom)["rows"][0]["status"] == "no_prediction"
