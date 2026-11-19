"""The "most used" badge on templates: who counts as popular, ties, and the minimum before anything is called a trend."""
import pathlib
import sys

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("fastapi")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.routers.templates import popular_ids  # noqa: E402


def test_nothing_is_popular_until_something_is_really_used():
    assert popular_ids([("a", 0), ("b", 1), ("c", 2)]) == set()


def test_top_three_are_badged():
    rows = [("a", 50), ("b", 40), ("c", 30), ("d", 20), ("e", 10)]
    assert popular_ids(rows) == {"a", "b", "c"}


def test_ties_at_the_cutoff_are_all_included_so_row_order_does_not_matter():
    rows = [("a", 10), ("b", 9), ("c", 9), ("d", 9), ("e", 4)]
    assert popular_ids(rows) == {"a", "b", "c", "d"}
    assert popular_ids(list(reversed(rows))) == {"a", "b", "c", "d"}


def test_fewer_than_three_qualifying_templates():
    assert popular_ids([("a", 5), ("b", 0)]) == {"a"}


def test_missing_counts_are_treated_as_zero():
    assert popular_ids([("a", None), ("b", 7)]) == {"b"}
