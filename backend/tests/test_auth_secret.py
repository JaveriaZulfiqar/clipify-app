"""The signing key must be private: no SECRET_KEY (or the old public default) means the app refuses to start,
unless local development opts in explicitly. Skipped where the web dependencies are not installed."""
import importlib.util
import pathlib

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("jose")
pytest.importorskip("dotenv")

PATH = pathlib.Path(__file__).resolve().parent.parent / "app" / "auth_utils.py"


def _load(monkeypatch, secret, allow_dev=None):
    # An empty string counts as "set" for python-dotenv, so the repo's .env cannot fill it in.
    monkeypatch.setenv("SECRET_KEY", secret)
    if allow_dev is None:
        monkeypatch.delenv("CLIPIFY_ALLOW_DEV_SECRET", raising=False)
    else:
        monkeypatch.setenv("CLIPIFY_ALLOW_DEV_SECRET", allow_dev)
    spec = importlib.util.spec_from_file_location("auth_utils_under_test", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_secret_refuses_to_start(monkeypatch):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _load(monkeypatch, "")


def test_public_default_is_rejected(monkeypatch):
    with pytest.raises(RuntimeError):
        _load(monkeypatch, "clipify_secret_key")


def test_dev_override_allows_default(monkeypatch):
    assert _load(monkeypatch, "", allow_dev="1").SECRET_KEY == "clipify_secret_key"


def test_real_secret_is_used_and_tokens_round_trip(monkeypatch):
    m = _load(monkeypatch, "a-long-private-test-secret-value-1234567890")
    token = m.create_access_token({"sub": "user-1"})
    assert m.decode_token(token)["sub"] == "user-1"
