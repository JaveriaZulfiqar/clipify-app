"""Shared FastAPI dependencies. get_current_user() is applied to every route
that needs an authenticated, Postgres-backed user — input, script, voice, and
every router added in later phases.
"""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth_utils import decode_token
from app.database import get_db
from app.models import User, TokenBlocklist


def get_user_from_token(token: str, db: Session) -> User:
    """The token-validation body shared by get_current_user (header-based,
    every normal HTTP route) and the WebSocket route in routers/ws.py — a
    browser's native WebSocket API can't set an Authorization header, so
    that route takes the token as a query param and validates it here
    instead of going through the header-reading wrapper below."""
    if not token:
        raise HTTPException(status_code=401, detail="No token provided")

    payload = decode_token(token)

    if payload.get("scope") == "pending_2fa":
        # A create_pending_2fa_token() token — proves Google auth succeeded,
        # not that 2FA has been completed. Every normal route (including
        # this one) refuses it; only /auth/2fa/login-verify accepts it.
        raise HTTPException(status_code=401, detail="Two-factor verification required")

    jti = payload.get("jti")
    if jti and db.query(TokenBlocklist).filter(TokenBlocklist.jti == jti).first():
        raise HTTPException(status_code=401, detail="Token has been revoked")

    google_sub = payload.get("sub")
    if not google_sub:
        raise HTTPException(status_code=401, detail="Malformed token")

    user = db.query(User).filter(User.google_sub == google_sub).first()
    if user is None:
        # /auth/callback creates the row at sign-in, so a valid token with no row means the account was deleted. It must not be
        # recreated from the token's claims: that would undo "delete my account" and skip the sign-up cap.
        raise HTTPException(status_code=401, detail="This account no longer exists. Sign in again to start a new one.")

    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    return get_user_from_token(token, db)
