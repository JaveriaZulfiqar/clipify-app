import csv
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("prep", Path(__file__).resolve().parent.parent / "scripts" / "prepare_training_csv.py")
prep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prep)


def test_duration_formats():
    assert prep.parse_duration("PT1M30S") == 90
    assert prep.parse_duration("PT1H2M3S") == 3723
    assert prep.parse_duration("1:30") == 90
    assert prep.parse_duration("01:01:30") == 3690
    assert prep.parse_duration("45") == 45
    assert prep.parse_duration("") is None and prep.parse_duration("abc") is None


def test_views_with_commas():
    assert prep.parse_views("1,234,567") == 1234567 and prep.parse_views("x") is None


def test_columns_are_found_by_common_names(tmp_path):
    p = tmp_path / "d.csv"
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["video_id", "channelTitle", "Title", "view_count", "publishedAt", "duration"])
        w.writerow(["a", "Chan A", "Hello 5 ways", "1,000", "2024-01-02T10:00:00Z", "PT45S"])
        w.writerow(["b", "Chan A", "", "5", "", ""])              # no title: dropped
        w.writerow(["c", "", "No channel", "5", "", ""])           # no channel: dropped
        w.writerow(["d", "Chan B", "Other", "n/a", "", ""])        # unreadable views: dropped
    rows, report = prep.convert([str(p)])
    assert rows == [["Chan A", "Hello 5 ways", 1000, 45.0, "2024-01-02T10:00:00Z"]]
    assert report["columns"][str(p)]["channel"] == "channelTitle"


def test_a_file_without_the_needed_columns_gives_nothing(tmp_path):
    p = tmp_path / "d.csv"
    p.write_text("foo,bar\n1,2\n")
    assert prep.convert([str(p)])[0] == []


def test_a_video_listed_on_many_days_is_kept_once_with_its_highest_views(tmp_path):
    p = tmp_path / "t.csv"
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["video_id", "channel_title", "title", "views", "publish_time"])
        for views in (100, 900, 400):
            w.writerow(["v1", "Chan A", "First", views, "2018-01-01T10:00:00.000Z"])
        w.writerow(["v2", "Chan A", "Second", 50, "2018-01-02T10:00:00.000Z"])
    rows, report = prep.convert([str(p)])
    assert sorted((r[1], r[2]) for r in rows) == [("First", 900), ("Second", 50)]
    assert report["kept"] == 2
