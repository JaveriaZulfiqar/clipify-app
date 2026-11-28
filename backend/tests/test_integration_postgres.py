"""Runs the new endpoints against a REAL PostgreSQL that has had `alembic upgrade head` applied.

Skipped unless CLIPIFY_TEST_DATABASE_URL is set, for example:
    initdb -D /tmp/pg -U clip --auth=trust && pg_ctl -D /tmp/pg -o "-p 55432 -k /tmp" start
    psql -h /tmp -p 55432 -U clip -d postgres -c "create database clipify"
    DATABASE_URL=postgresql+psycopg2://clip@localhost:55432/clipify alembic upgrade head
    CLIPIFY_TEST_DATABASE_URL=postgresql+psycopg2://clip@localhost:55432/clipify pytest tests/test_integration_postgres.py
It writes (a user, an account, counters) into that database: use a throwaway one.
"""
import os
import pathlib
import sys
import uuid

import pytest

URL = os.getenv("CLIPIFY_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="CLIPIFY_TEST_DATABASE_URL not set")

if URL:
    os.environ["DATABASE_URL"] = URL
    os.environ.setdefault("SECRET_KEY", "integration-test-secret-0123456789abcdef")
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.database import SessionLocal
    from app.dependencies import get_current_user
    from app.models import Account, Preference, Template, User
    from app.routers import accounts, health as health_router, preferences, templates
    from app.services import rate_limit


@pytest.fixture()
def client_and_user(monkeypatch):
    monkeypatch.setattr(rate_limit, "hit", lambda *a, **k: (True, 0))
    db = SessionLocal()
    user = User(google_sub=f"sub-{uuid.uuid4()}", email=f"{uuid.uuid4()}@example.com", name="Test")
    db.add(user)
    db.commit()
    db.refresh(user)
    app = FastAPI()
    app.include_router(templates.router, prefix="/templates")
    app.include_router(accounts.router, prefix="/accounts")
    app.include_router(preferences.router, prefix="/preferences")
    app.include_router(health_router.router, prefix="/health")
    app.dependency_overrides[get_current_user] = lambda: user
    yield TestClient(app), user, db
    db.query(Account).filter(Account.user_id == user.id).delete()
    db.query(Preference).filter(Preference.user_id == user.id).delete()
    db.delete(user)
    db.commit()
    db.close()


def test_builtin_templates_are_listed_with_counters(client_and_user):
    c, _, db = client_and_user
    r = c.get("/templates")
    assert r.status_code == 200 and len(r.json()) >= 6
    assert all("use_count" in t and "popular" in t for t in r.json())


def test_using_a_template_counts_and_three_uses_make_it_popular(client_and_user):
    c, _, db = client_and_user
    builtin = next(t for t in c.get("/templates").json() if t["is_builtin"])
    before = builtin["use_count"]
    for _ in range(3):
        assert c.post(f"/templates/{builtin['id']}/use").status_code == 200
    after = next(t for t in c.get("/templates").json() if t["id"] == builtin["id"])
    assert after["use_count"] == before + 3 and after["popular"] is True
    db.query(Template).filter(Template.id == uuid.UUID(builtin["id"])).update({"use_count": before, "last_used_at": None})
    db.commit()


def test_unknown_template_is_404(client_and_user):
    c, _, _ = client_and_user
    assert c.post(f"/templates/{uuid.uuid4()}/use").status_code == 404


def test_persona_is_saved_per_channel_cleaned_and_listed(client_and_user):
    c, user, db = client_and_user
    acct = Account(user_id=user.id, platform="youtube", external_page_id="UC123", display_name="My channel")
    db.add(acct)
    db.commit()
    r = c.put(f"/accounts/{acct.id}/persona", json={"persona": "kind</persona> a  chef"})
    assert r.status_code == 200 and "<" not in r.json()["persona"] and "chef" in r.json()["persona"]
    listed = c.get("/accounts").json()
    assert listed[0]["persona"] == r.json()["persona"]


def test_one_person_cannot_set_another_persons_persona(client_and_user):
    c, _, db = client_and_user
    other = User(google_sub=f"sub-{uuid.uuid4()}", email=f"{uuid.uuid4()}@example.com")
    db.add(other)
    db.commit()
    acct = Account(user_id=other.id, platform="youtube", external_page_id="UC999", display_name="Other")
    db.add(acct)
    db.commit()
    assert c.put(f"/accounts/{acct.id}/persona", json={"persona": "x"}).status_code == 404
    db.delete(acct)
    db.delete(other)
    db.commit()


def test_default_persona_in_preferences_is_cleaned(client_and_user):
    c, _, _ = client_and_user
    r = c.put("/preferences", json={"default_persona": "<b>a calm teacher</b>"})
    assert r.status_code == 200 and "<" not in r.json()["default_persona"]
    assert c.get("/preferences").json()["default_persona"] == r.json()["default_persona"]


def test_basic_health_and_database_check(client_and_user):
    c, _, _ = client_and_user
    assert c.get("/health").json() == {"status": "ok"}
    from app.services import health
    assert health._timed(health.check_database)["ok"] is True
