"""A Google refresh token that Google no longer accepts must give a clear "reconnect" error and flag the account."""
import asyncio
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

httpx = pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from app.services import token_refresh as tr  # noqa: E402


class FakeDb:
    commits = 0

    def commit(self):
        self.commits += 1


def account(expired=True):
    exp = datetime.now(timezone.utc) + (timedelta(minutes=-5) if expired else timedelta(hours=1))
    return SimpleNamespace(id="a1", access_token="old", refresh_token="r", token_expires_at=exp, needs_reauth=False)


def patch_google(monkeypatch, response):
    real = httpx.AsyncClient
    monkeypatch.setattr(tr.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(lambda req: response), **kw))


def test_invalid_grant_flags_the_account_and_says_reconnect(monkeypatch):
    patch_google(monkeypatch, httpx.Response(400, json={"error": "invalid_grant", "error_description": "Bad Request"}))
    acc, db = account(), FakeDb()
    with pytest.raises(tr.GoogleReauthRequired) as e:
        asyncio.run(tr.get_valid_google_access_token(db, acc))
    assert "reconnect" in str(e.value).lower() and "invalid_grant" not in str(e.value)
    assert acc.needs_reauth is True and db.commits == 1


def test_other_google_errors_keep_their_text_and_do_not_flag_the_account(monkeypatch):
    patch_google(monkeypatch, httpx.Response(503, text="try later"))
    acc, db = account(), FakeDb()
    with pytest.raises(RuntimeError) as e:
        asyncio.run(tr.get_valid_google_access_token(db, acc))
    assert not isinstance(e.value, tr.GoogleReauthRequired) and "try later" in str(e.value)
    assert acc.needs_reauth is False


def test_a_still_valid_token_is_returned_without_asking_google(monkeypatch):
    monkeypatch.setattr(tr.httpx, "AsyncClient", lambda **kw: pytest.fail("no request needed"))
    assert asyncio.run(tr.get_valid_google_access_token(FakeDb(), account(expired=False))) == "old"
