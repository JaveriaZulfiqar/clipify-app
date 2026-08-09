"""Shared FastAPI dependencies. get_current_user() is applied to every route
that needs an authenticated, Postgres-backed user — input, script, voice, and
every router added in later phases.
"""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth_utils import decode_token
from app.database import get_db
from app.models import User, TokenBlocklist


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="No token provided")

    payload = decode_token(token)

    jti = payload.get("jti")
    if jti and db.query(TokenBlocklist).filter(TokenBlocklist.jti == jti).first():
        raise HTTPException(status_code=401, detail="Token has been revoked")

    google_sub = payload.get("sub")
    if not google_sub:
        raise HTTPException(status_code=401, detail="Malformed token")

    user = db.query(User).filter(User.google_sub == google_sub).first()
    if user is None:
        # Defensive fallback — normally /auth/callback already created this row.
        user = User(
            google_sub=google_sub,
            email=payload.get("email"),
            name=payload.get("name"),
            picture=payload.get("picture", ""),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    return user
