"""JWT creation/verification shared by the /auth router and the get_current_user
dependency used by every other router. Kept separate from routers/auth.py so
dependencies.py can import it without creating a router-to-router import cycle.
"""
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from fastapi import HTTPException
from jose import jwt, JWTError

# main.py loads .env too, but this module is imported first.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

# The old fallback was a public string, so anyone could forge a login token on
# a server that forgot to set SECRET_KEY. Refuse to start instead; local
# development can opt in to an insecure key with CLIPIFY_ALLOW_DEV_SECRET=1.
_INSECURE_DEFAULT = "clipify_secret_key"
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY or SECRET_KEY == _INSECURE_DEFAULT:
    if os.getenv("CLIPIFY_ALLOW_DEV_SECRET") == "1":
        SECRET_KEY = _INSECURE_DEFAULT
        logging.getLogger("uvicorn.error").warning("SECRET_KEY not set: using the insecure development key")
    else:
        raise RuntimeError(
            "SECRET_KEY is missing (or is the public default). Set it to a long random value in .env, "
            "e.g. `python3 -c \"import secrets; print(secrets.token_urlsafe(48))\"`. "
            "For local development only, set CLIPIFY_ALLOW_DEV_SECRET=1."
        )
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
PENDING_2FA_TOKEN_EXPIRE_MINUTES = 5


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "jti": str(uuid.uuid4())})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_pending_2fa_token(data: dict) -> str:
    """A short-lived, narrowly-scoped token minted right after Google
    sign-in succeeds for an account with 2FA enabled — proves "this browser
    just completed Google auth" without yet granting API access. Carries
    scope="pending_2fa" so get_user_from_token (dependencies.py) refuses it
    on every normal route; only /auth/2fa/login-verify accepts it, and only
    to exchange it for a real access token once the TOTP code checks out.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=PENDING_2FA_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "jti": str(uuid.uuid4()), "scope": "pending_2fa"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
