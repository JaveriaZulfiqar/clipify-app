"""JWT creation/verification shared by the /auth router and the get_current_user
dependency used by every other router. Kept separate from routers/auth.py so
dependencies.py can import it without creating a router-to-router import cycle.
"""
import os
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from jose import jwt, JWTError

SECRET_KEY = os.getenv("SECRET_KEY", "clipify_secret_key")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "jti": str(uuid.uuid4())})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
