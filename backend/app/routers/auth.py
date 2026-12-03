import io
import mimetypes
import os
import uuid
from datetime import datetime, timezone
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request, Depends, UploadFile, File, Form, Response
from fastapi.responses import RedirectResponse, JSONResponse
from authlib.integrations.starlette_client import OAuth
import pyotp
import qrcode
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth_utils import create_access_token, create_pending_2fa_token, decode_token
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, TokenBlocklist
from app.services import storage
from app.services.account_erasure import erase_user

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


def _signups_full(db: Session) -> bool:
    try:
        cap = int(os.getenv("MAX_USERS", "0") or 0)
    except ValueError:
        return False
    return cap > 0 and db.query(User).count() >= cap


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
        if user is None and _signups_full(db):
            # A public sign-in page lets anyone with a Google account in; every video spends free-tier quota and server time, so the
            # number of accounts is capped (MAX_USERS in the environment; empty or 0 means no cap).
            return RedirectResponse(url=f"{os.getenv('FRONTEND_URL', 'http://localhost:8080')}/login?full=1")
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

        token_claims = {
            "sub":     user_info["sub"],
            "email":   user_info["email"],
            "name":    user_info.get("name"),
            "picture": user_info.get("picture", ""),
        }
        frontend_base = os.getenv("FRONTEND_URL", "http://localhost:8080")

        if user.totp_enabled:
            # Google auth succeeded, but that's only the first factor for
            # this account — hand back a narrowly-scoped pending token
            # (rejected by every real route, see dependencies.py) and send
            # the browser to the code-entry page instead of straight in.
            pending_token = create_pending_2fa_token(token_claims)
            frontend_url = f"{frontend_base}/auth/verify-2fa?token={pending_token}"
        else:
            access_token = create_access_token(token_claims)
            frontend_url = f"{frontend_base}/auth/success?token={access_token}"
        return RedirectResponse(url=frontend_url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OAuth callback failed: {str(e)}")


@router.get("/me")
async def get_me(user: User = Depends(get_current_user)):
    # Reads the live DB row (via get_current_user) rather than decoding the
    # JWT's own baked-in claims — the token is minted once at login, so a
    # custom avatar set afterward would never show up in a stale decode.
    return {
        "email": user.email,
        "name": user.name,
        "picture": user.picture,
        "avatar_url": user.avatar_url,
        "avatar_color": user.avatar_color,
        "totp_enabled": user.totp_enabled,
    }


# A handful of muted, distinct swatches — not the primary/accent-2 brand
# hues themselves, so a color avatar reads as "this person's color", not
# "an unstyled bit of brand chrome" sitting in the sidebar next to the
# actual brand accent.
AVATAR_COLORS = [
    "#e07a5f", "#3d9a8b", "#5b7fbf", "#c9a227",
    "#9b6bb3", "#5f9e5f", "#d1667f", "#6b8f9e",
]


@router.post("/me/avatar/upload")
async def upload_avatar(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload an image file")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image is too large (max 5MB)")

    ext = os.path.splitext(file.filename or "")[1] or ".jpg"
    storage.ensure_bucket()
    key = f"avatar/{user.id}/{uuid.uuid4()}{ext}"
    storage_url = storage.upload_fileobj(io.BytesIO(data), key, content_type=file.content_type)

    user.avatar_url = storage_url
    user.avatar_color = None  # an uploaded photo replaces a color avatar, not layers with it
    db.commit()
    return {"avatar_url": user.avatar_url, "avatar_color": user.avatar_color}


@router.post("/me/avatar/color")
def set_avatar_color(color: str = Form(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if color not in AVATAR_COLORS:
        raise HTTPException(status_code=400, detail="Unknown avatar color")
    user.avatar_color = color
    user.avatar_url = None
    db.commit()
    return {"avatar_url": user.avatar_url, "avatar_color": user.avatar_color}


@router.get("/me/avatar/image")
def download_avatar_image(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Streams the uploaded avatar through the backend rather than handing
    back a raw storage_url — same reasoning as the thumbnail/video download
    routes: on a real deploy, MinIO/S3 is only reachable from the server
    itself, so a plain <img src> pointed at storage_url renders blank."""
    if not user.avatar_url:
        raise HTTPException(status_code=404, detail="No avatar uploaded")
    key = storage.key_from_storage_url(user.avatar_url)
    data = storage.download_bytes(key)
    media_type = mimetypes.guess_type(key)[0] or "image/jpeg"
    return Response(content=data, media_type=media_type)


@router.delete("/me/avatar")
def clear_avatar(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.avatar_url = None
    user.avatar_color = None
    db.commit()
    return {"avatar_url": None, "avatar_color": None}


TOTP_ISSUER = "Clipify"


@router.post("/me/2fa/setup")
def setup_2fa(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Generates a fresh secret and stores it, but does NOT enable 2FA yet —
    only /me/2fa/verify does that, once the user proves (by entering a code)
    that they actually saved it in an authenticator app. Calling this again
    before verifying just issues a new secret, discarding the unconfirmed
    one — safe, since nothing depends on it until it's verified."""
    if user.totp_enabled:
        raise HTTPException(status_code=400, detail="Two-factor authentication is already enabled")
    user.totp_secret = pyotp.random_base32()
    db.commit()
    otpauth_url = pyotp.totp.TOTP(user.totp_secret).provisioning_uri(name=user.email, issuer_name=TOTP_ISSUER)
    return {"secret": user.totp_secret, "otpauth_url": otpauth_url}


@router.get("/me/2fa/qrcode")
def get_2fa_qrcode(user: User = Depends(get_current_user)):
    """A scannable QR for the otpauth:// URL from /me/2fa/setup, rendered
    server-side (qrcode + Pillow, both free/offline) rather than pulling in
    a frontend QR library for one image."""
    if not user.totp_secret:
        raise HTTPException(status_code=400, detail="Call /me/2fa/setup first")
    otpauth_url = pyotp.totp.TOTP(user.totp_secret).provisioning_uri(name=user.email, issuer_name=TOTP_ISSUER)
    img = qrcode.make(otpauth_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/me/2fa/verify")
def verify_2fa_setup(code: str = Form(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Confirms setup and turns 2FA on — the actual security boundary
    change. Everything before this point is inert (a secret sitting unused
    in the DB); every subsequent login for this account now requires it."""
    if not user.totp_secret:
        raise HTTPException(status_code=400, detail="Call /me/2fa/setup first")
    if not pyotp.totp.TOTP(user.totp_secret).verify(code, valid_window=1):
        raise HTTPException(status_code=400, detail="That code didn't match — check the time on your device and try again")
    user.totp_enabled = True
    db.commit()
    return {"totp_enabled": True}


@router.post("/me/2fa/disable")
def disable_2fa(code: str = Form(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Requires a valid code to turn off, not just being logged in — proves
    whoever's disabling it still holds the authenticator, the same way
    Instagram/most apps gate turning 2FA off."""
    if not user.totp_enabled:
        raise HTTPException(status_code=400, detail="Two-factor authentication isn't enabled")
    if not pyotp.totp.TOTP(user.totp_secret).verify(code, valid_window=1):
        raise HTTPException(status_code=400, detail="That code didn't match")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    return {"totp_enabled": False}


@router.post("/2fa/login-verify")
def login_verify_2fa(request: Request, code: str = Form(...), db: Session = Depends(get_db)):
    """Exchanges a pending_2fa token (from /auth/callback, see there) for a
    real access token, once the submitted code checks out. Deliberately
    doesn't go through get_current_user — that dependency rejects pending
    tokens on purpose (dependencies.py) — so this decodes the token itself
    and requires exactly the opposite: scope MUST be pending_2fa.
    """
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="No token provided")
    payload = decode_token(token)
    if payload.get("scope") != "pending_2fa":
        raise HTTPException(status_code=400, detail="Not a pending two-factor sign-in")

    user = db.query(User).filter(User.google_sub == payload.get("sub")).first()
    if user is None or not user.totp_enabled or not user.totp_secret:
        raise HTTPException(status_code=400, detail="Two-factor authentication isn't set up for this account")
    if not pyotp.totp.TOTP(user.totp_secret).verify(code, valid_window=1):
        raise HTTPException(status_code=400, detail="That code didn't match — check the time on your device and try again")

    access_token = create_access_token({
        "sub": user.google_sub, "email": user.email, "name": user.name, "picture": user.picture or "",
    })
    return {"access_token": access_token}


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


class DeleteAccountRequest(BaseModel):
    confirm_email: str


@router.delete("/me")
def delete_my_account(data: DeleteAccountRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Deletes the signed-in person and all their data (projects, videos, thumbnails, published-video records, connected channels).
    The person must type their own email as confirmation, so a stray request cannot do it. Videos already posted to YouTube are not
    touched: they belong to the channel."""
    if data.confirm_email.strip().lower() != (user.email or "").strip().lower():
        raise HTTPException(status_code=400, detail="Type your account email exactly to confirm.")
    return {"status": "deleted", **erase_user(db, user)}


@router.get("/health")
def health():
    return {"status": "ok", "module": "auth"}
