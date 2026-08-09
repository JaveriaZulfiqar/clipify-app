import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from authlib.integrations.starlette_client import OAuth
from sqlalchemy.orm import Session

from app.auth_utils import create_access_token, decode_token
from app.database import get_db
from app.models import User, TokenBlocklist

# Load .env explicitly from project root
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))

router = APIRouter()

GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")

oauth = OAuth()
oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


@router.get("/login")
async def login(request: Request):
    redirect_uri = os.getenv("AUTH_CALLBACK_URL", "http://localhost:8000/auth/callback")
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/callback")
async def callback(request: Request, db: Session = Depends(get_db)):
    try:
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get("userinfo")
        if not user_info:
            raise HTTPException(status_code=400, detail="Could not get user info")

        # Upsert the User row now, at login, rather than lazily on first
        # protected-route call — keeps "sign in" and "user exists in Postgres"
        # the same event.
        user = db.query(User).filter(User.google_sub == user_info["sub"]).first()
        if user is None:
            user = User(
                google_sub=user_info["sub"],
                email=user_info["email"],
                name=user_info.get("name"),
                picture=user_info.get("picture", ""),
            )
            db.add(user)
        else:
            user.email = user_info["email"]
            user.name = user_info.get("name")
            user.picture = user_info.get("picture", "")
        db.commit()

        access_token = create_access_token({
            "sub":     user_info["sub"],
            "email":   user_info["email"],
            "name":    user_info.get("name"),
            "picture": user_info.get("picture", ""),
        })

        frontend_url = f"{os.getenv('FRONTEND_URL', 'http://localhost:8080')}/auth/success?token={access_token}"
        return RedirectResponse(url=frontend_url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OAuth callback failed: {str(e)}")


@router.get("/me")
async def get_me(request: Request):
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=401, detail="No token provided")
    payload = decode_token(token)
    return {
        "email":   payload.get("email"),
        "name":    payload.get("name"),
        "picture": payload.get("picture"),
    }


@router.get("/logout")
async def logout(request: Request, db: Session = Depends(get_db)):
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if token:
        payload = decode_token(token)
        jti = payload.get("jti")
        exp = payload.get("exp")
        if jti and not db.query(TokenBlocklist).filter(TokenBlocklist.jti == jti).first():
            db.add(TokenBlocklist(
                jti=jti,
                expires_at=datetime.fromtimestamp(exp, tz=timezone.utc) if exp else datetime.now(timezone.utc),
            ))
            db.commit()
    return JSONResponse({"message": "Logged out successfully"})


@router.get("/health")
def health():
    return {"status": "ok", "module": "auth"}
