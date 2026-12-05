"""The thumbnail that goes out is the one the person chose, not the newest candidate offered or the highest version number."""
from datetime import datetime, timedelta
from types import SimpleNamespace

from app.models import Artifact
from app.services import artifacts

T0 = datetime(2026, 12, 5, 12, 0)


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def order_by(self, *a, **k):
        return self

    def limit(self, n):
        return self

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, jobs, thumbs):
        self.jobs, self.thumbs = jobs, thumbs

    def query(self, what):
        # The real query orders newest first; the fake hands the rows over already in that order.
        return FakeQuery(self.thumbs if what is Artifact else self.jobs)


def thumb(minutes, version, candidate, name):
    return SimpleNamespace(id=name, created_at=T0 + timedelta(minutes=minutes), version_number=version,
                           metadata_json={"candidate": candidate})


def newest_first(*rows):
    return sorted(rows, key=lambda r: r.created_at, reverse=True)


def test_the_chosen_one_beats_newer_candidates():
    rows = newest_first(thumb(0, 1, True, "a"), thumb(1, 2, False, "picked"), thumb(5, 3, True, "offered later"))
    got = artifacts.chosen_thumbnail(FakeDB([SimpleNamespace(id=1)], rows), "p", "youtube")
    assert got.id == "picked"


def test_a_choice_in_a_newer_run_wins_even_with_a_lower_version_number():
    rows = newest_first(thumb(0, 9, False, "old run v9"), thumb(30, 2, False, "new run v2"))
    assert artifacts.chosen_thumbnail(FakeDB([SimpleNamespace(id=1), SimpleNamespace(id=2)], rows), "p", None).id == "new run v2"


def test_without_any_choice_the_newest_candidate_is_used():
    rows = newest_first(thumb(0, 1, True, "first"), thumb(2, 2, True, "second"))
    assert artifacts.chosen_thumbnail(FakeDB([SimpleNamespace(id=1)], rows), "p", None).id == "second"


def test_nothing_without_a_run_or_a_thumbnail():
    assert artifacts.chosen_thumbnail(FakeDB([], []), "p", None) is None
    assert artifacts.chosen_thumbnail(FakeDB([SimpleNamespace(id=1)], []), "p", None) is None


# ---- thumbnail history (Projects → Thumbnails and the Studio's "Your thumbnails")

def shot(minutes, version, candidate, name, url, **meta):
    return SimpleNamespace(id=name, created_at=T0 + timedelta(minutes=minutes), version_number=version, storage_url=url,
                           platform=None, metadata_json={"candidate": candidate, **meta})


def history(rows, platform="youtube"):
    return artifacts.thumbnail_history(FakeDB([SimpleNamespace(id=1)], newest_first(*rows)), SimpleNamespace(id="p", platform=platform))


def test_history_lists_each_picture_once_newest_first_with_the_pick_marked():
    rows = [shot(0, 1, True, "offer A", "a.png", source="style:reaction"), shot(0, 2, True, "offer B", "b.png", source="style:duo"),
            shot(1, 3, False, "picked B", "b.png", source="style:duo"), shot(9, 4, True, "later offer C", "c.png", source="ai")]
    got = history(rows)
    assert [g["artifact_id"] for g in got] == ["later offer C", "picked B", "offer A"]   # B's pick and its offer are one picture
    assert [g["chosen"] for g in got] == [False, True, False]
    assert got[1]["chosen_for"] == ["youtube"] and got[1]["label"] == "Style: duo" and got[0]["label"] == "AI picture"


def test_a_suggestion_nobody_picked_is_not_called_chosen():
    got = history([shot(0, 1, True, "a", "a.png"), shot(1, 2, True, "b", "b.png")])
    assert not any(g["chosen"] for g in got) and not any(g["picked_before"] for g in got)


def test_studio_saves_are_editable_and_labelled():
    got = history([shot(0, 1, False, "s", "s.png", source="studio", design={"width": 1280, "height": 720, "layers": []})])
    assert got[0]["editable"] is True and got[0]["label"] == "Made in the Studio" and got[0]["chosen"] is True


def test_no_runs_means_no_history():
    assert artifacts.thumbnail_history(FakeDB([], []), SimpleNamespace(id="p", platform="youtube")) == []


def test_labels_read_like_words():
    assert artifacts.thumbnail_label({"source": "style:bignumber"}) == "Style: big number"
    assert artifacts.thumbnail_label({"source": "template:beforeafter"}) == "Layout: before/after"
    assert artifacts.thumbnail_label({}) == "Thumbnail"
