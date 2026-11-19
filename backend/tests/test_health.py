"""The overall health verdict is computed by plain code from the individual checks."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import health  # noqa: E402

OK = {"ok": True, "detail": "", "ms": 1}


def bad(msg="x"):
    return {"ok": False, "detail": msg, "ms": 1}


def all_ok():
    return {"database": OK, "redis": OK, "storage": OK, "worker": OK}


def test_everything_fine_is_ok():
    assert health.summarize(all_ok(), 40.0, 0) == {"status": "ok", "problems": []}


def test_database_redis_or_storage_failing_means_down():
    for name in ("database", "redis", "storage"):
        c = all_ok(); c[name] = bad("refused")
        r = health.summarize(c, 40.0, 0)
        assert r["status"] == "down" and name in r["problems"][0]


def test_worker_not_answering_is_degraded_not_down():
    c = all_ok(); c["worker"] = bad("no worker answered")
    assert health.summarize(c, 40.0, 0)["status"] == "degraded"


def test_disk_thresholds():
    assert health.summarize(all_ok(), 84.9, 0)["status"] == "ok"
    assert health.summarize(all_ok(), 85.0, 0)["status"] == "degraded"
    assert health.summarize(all_ok(), 95.0, 0)["status"] == "down"


def test_long_queue_is_degraded():
    assert health.summarize(all_ok(), 10.0, health.QUEUE_WARN)["status"] == "degraded"
    assert health.summarize(all_ok(), 10.0, health.QUEUE_WARN - 1)["status"] == "ok"


def test_unknown_disk_or_queue_do_not_raise_alarms():
    assert health.summarize(all_ok(), None, None)["status"] == "ok"


def test_down_wins_over_degraded():
    c = all_ok(); c["redis"] = bad("refused"); c["worker"] = bad("none")
    assert health.summarize(c, 90.0, 50)["status"] == "down"


def test_a_failing_check_is_reported_not_raised():
    r = health._timed(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert r["ok"] is False and "boom" in r["detail"]
