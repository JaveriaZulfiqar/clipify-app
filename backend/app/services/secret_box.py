"""Encryption at rest for stored secrets (OAuth access and refresh tokens, the 2FA secret).

Before this, a database leak or a copied backup exposed working YouTube tokens in plain text. Values are now encrypted with Fernet
(AES-128-CBC + HMAC, from the `cryptography` package, already a dependency through python-jose) before they are written and decrypted when read, in one
place: the `EncryptedString` column type, so the rest of the code keeps reading and writing ordinary strings.

Key: `TOKEN_ENCRYPTION_KEY` (a Fernet key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
If it is not set, a key is derived from the private `SECRET_KEY` so the feature works without extra setup; set a dedicated key in production
so that rotating the login secret does not make stored tokens unreadable.
Existing plain-text rows keep working (a value without the `enc:v1:` prefix is returned as-is) and are encrypted by `scripts/encrypt_tokens.py`
or the next time they are saved. A value that cannot be decrypted (wrong key) reads as missing and is logged, which shows up as "reconnect needed".
"""
import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.types import String, TypeDecorator

log = logging.getLogger("uvicorn.error")
PREFIX = "enc:v1:"
_fernet: Fernet | None = None


def _get() -> Fernet:
    global _fernet
    if _fernet is None:
        key = os.getenv("TOKEN_ENCRYPTION_KEY", "").strip()
        if not key:
            secret = os.getenv("SECRET_KEY", "")
            if not secret:
                raise RuntimeError("Set TOKEN_ENCRYPTION_KEY (or a private SECRET_KEY) so stored tokens can be encrypted")
            key = base64.urlsafe_b64encode(hashlib.sha256(("clipify-token-key|" + secret).encode()).digest()).decode()
        _fernet = Fernet(key.encode())
    return _fernet


def reset() -> None:
    """For tests: forget the cached key so a changed environment takes effect."""
    global _fernet
    _fernet = None


def encrypt(value: str | None) -> str | None:
    if value is None or value == "":
        return value
    if value.startswith(PREFIX):
        return value                      # already encrypted (e.g. copied between rows)
    return PREFIX + _get().encrypt(value.encode()).decode()


def decrypt(value: str | None) -> str | None:
    if value is None or not value.startswith(PREFIX):
        return value                      # empty, or a legacy plain-text row
    try:
        return _get().decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        log.warning("a stored secret could not be decrypted (encryption key changed?); treating it as missing")
        return None


class EncryptedString(TypeDecorator):
    """A String column whose value is encrypted in the database and plain in Python."""
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt(value)

    def process_result_value(self, value, dialect):
        return decrypt(value)
