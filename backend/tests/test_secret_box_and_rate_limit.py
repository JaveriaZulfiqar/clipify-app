import pytest

from app.services import rate_limit as rl, secret_box as sb


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "a-private-test-secret")
    monkeypatch.delenv("TOKEN_ENCRYPTION_KEY", raising=False)
    sb.reset()
    yield
    sb.reset()


def test_round_trip_and_ciphertext_hides_the_value():
    enc = sb.encrypt("ya29.super-secret-token")
    assert enc.startswith(sb.PREFIX) and "super-secret" not in enc
    assert sb.decrypt(enc) == "ya29.super-secret-token"
    assert sb.encrypt("x") != sb.encrypt("x")             # random each time (Fernet)


def test_none_empty_and_legacy_plaintext_pass_through():
    assert sb.encrypt(None) is None and sb.encrypt("") == "" and sb.decrypt(None) is None
    assert sb.decrypt("old-plain-token") == "old-plain-token"      # rows written before encryption still work
    assert sb.encrypt(sb.encrypt("t")) == sb.encrypt("t") or sb.decrypt(sb.encrypt(sb.encrypt("t"))) == "t"


def test_wrong_key_reads_as_missing_not_a_crash(monkeypatch):
    enc = sb.encrypt("token")
    monkeypatch.setenv("SECRET_KEY", "a-different-secret")
    sb.reset()
    assert sb.decrypt(enc) is None


def test_dedicated_key_is_used_when_set(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    sb.reset()
    enc = sb.encrypt("t")
    monkeypatch.setenv("SECRET_KEY", "changed")             # rotating the login secret must not break stored tokens
    sb.reset()
    assert sb.decrypt(enc) == "t"


def test_column_type_encrypts_on_write_and_decrypts_on_read():
    col = sb.EncryptedString()
    stored = col.process_bind_param("refresh-abc", None)
    assert stored.startswith(sb.PREFIX) and col.process_result_value(stored, None) == "refresh-abc"
    assert col.process_bind_param(None, None) is None


def test_missing_key_material_fails_loudly(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    sb.reset()
    with pytest.raises(RuntimeError):
        sb.encrypt("x")


def test_rate_limit_memory_fallback_blocks_after_the_limit_and_recovers(monkeypatch):
    monkeypatch.setattr(rl, "_client", lambda: (_ for _ in ()).throw(RuntimeError("redis down")))
    rl._memory.clear()
    t = 1000.0
    assert [rl.hit("k", 3, 10, now=t + i)[0] for i in range(4)] == [True, True, True, False]
    assert rl.hit("other", 3, 10, now=t)[0] is True          # a different key is counted separately
    assert rl.hit("k", 3, 10, now=t + 11)[0] is True         # the window has passed


def test_rate_limit_with_a_fake_redis_counts_per_window(monkeypatch):
    class R:
        def __init__(self): self.d = {}
        def incr(self, k): self.d[k] = self.d.get(k, 0) + 1; return self.d[k]
        def expire(self, k, s): pass
    r = R()
    monkeypatch.setattr(rl, "_client", lambda: r)
    res = [rl.hit("u", 2, 60, now=120.0) for _ in range(3)]
    assert [x[0] for x in res] == [True, True, False] and res[2][1] == 60.0
    assert rl.hit("u", 2, 60, now=181.0)[0] is True            # next window


def test_dependency_raises_429_with_retry_after(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setattr(rl, "hit", lambda *a, **k: (False, 12.3))
    dep = rl.limit("script", 1, 60)
    with pytest.raises(HTTPException) as e:
        dep(user=type("U", (), {"id": "u1"})())
    assert e.value.status_code == 429 and e.value.headers["Retry-After"] == "13"
