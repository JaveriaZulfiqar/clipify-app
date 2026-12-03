"""Linked YouTube/Facebook account management.

Connecting an account from an already-authenticated session needs a top-level
browser redirect to Google/Facebook, which can't carry an Authorization header.
Instead of putting the raw JWT in a URL (logs/referrers), the authenticated
POST /accounts/{platform}/connect call mints a short-lived, single-use "link
ticket" in Redis mapping ticket -> user_id; only that opaque ticket goes in
the redirect URL. The ticket is exchanged for the user id once, server-side,
before handing off to the provider's OAuth screen.

YouTube reuses the existing GOOGLE_CLIENT_ID/SECRET (same Google Cloud
project as login) with an incremental read-only scope — no new external app
needed, but the new redirect URI below must be added to that OAuth client's
allowed redirect URIs in Google Cloud Console.

Facebook has no credentials configured yet in this codebase. The endpoints
are fully implemented but return a clear "not configured" error until
FACEBOOK_APP_ID/FACEBOOK_APP_SECRET are set (Phase 4 adds these when
publish-scope Facebook integration is built) — this is a real external
dependency (a Facebook Developer App must exist), not something that can be
faked into working.
"""
import os
import uuid
from datetime import datetime, timezone

import httpx
import redis as redis_lib
from authlib.integrations.starlette_client import OAuth
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Account, PublishJob, VideoMetrics, VideoInsight
from app.services import persona as persona_service
from app.services.token_refresh import get_valid_google_access_token

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))

router = APIRouter()

GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
FACEBOOK_APP_ID      = os.getenv("FACEBOOK_APP_ID")
FACEBOOK_APP_SECRET  = os.getenv("FACEBOOK_APP_SECRET")
BACKEND_BASE_URL     = os.getenv("BACKEND_BASE_URL", "http://localhost:8000")
FRONTEND_URL         = os.getenv("FRONTEND_URL", "http://localhost:8080")
REDIS_URL            = os.getenv("REDIS_URL", "redis://localhost:6379/0")

redis_client = redis_lib.from_url(REDIS_URL, decode_responses=True)
LINK_TICKET_TTL = 300  # seconds

oauth = OAuth()
# Incremental scopes on the same Google Cloud client used for login — Phase 1
# added youtube.readonly (list channels); Phase 4 adds youtube.upload
# (publish) and yt-analytics.readonly (Phase 5's stats pull) at once, so a
# user who connects now only has to go through Google's consent screen once
# rather than a second re-consent flow later just for analytics. youtube.force-ssl
# was added later, specifically for thumbnails.set — youtube.upload alone
# doesn't cover it — so an account connected before this line existed needs
# one more reconnect to pick it up (needs_reauth won't flag this on its own
# since the existing token is otherwise still valid; publish_video's thumbnail
# attach will just fail with a scope error until then).
YOUTUBE_SCOPES = (
    "openid email "
    "https://www.googleapis.com/auth/youtube.readonly "
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.force-ssl "
    "https://www.googleapis.com/auth/yt-analytics.readonly"
)
oauth.register(
    name="google_youtube",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": YOUTUBE_SCOPES},
)

FACEBOOK_CONFIGURED = bool(FACEBOOK_APP_ID and FACEBOOK_APP_SECRET)
# pages_show_list alone only lists Pages — actually publishing a Reel via
# upload_reel's video_reels endpoint needs pages_manage_posts too, and Meta
# only issues a Page token with that permission if it was in the scope the
# user consented to here.
FACEBOOK_SCOPES = "public_profile,pages_show_list,pages_manage_posts,pages_read_engagement"
if FACEBOOK_CONFIGURED:
    oauth.register(
        name="facebook",
        client_id=FACEBOOK_APP_ID,
        client_secret=FACEBOOK_APP_SECRET,
        access_token_url="https://graph.facebook.com/oauth/access_token",
        authorize_url="https://www.facebook.com/dialog/oauth",
        api_base_url="https://graph.facebook.com/",
        client_kwargs={"scope": FACEBOOK_SCOPES},
    )


class AccountResponse(BaseModel):
    id: uuid.UUID
    platform: str
    external_page_id: str
    display_name: str | None
    scopes: str | None
    needs_reauth: bool
    persona: str = ""


class PersonaRequest(BaseModel):
    persona: str = ""


class ConnectResponse(BaseModel):
    redirect_url: str


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "accounts"}


@router.get("", response_model=list[AccountResponse])
def list_accounts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    accounts = db.query(Account).filter(Account.user_id == user.id).all()
    return [
        AccountResponse(
            id=a.id,
            platform=a.platform,
            external_page_id=a.external_page_id,
            display_name=a.display_name,
            scopes=a.scopes,
            # YouTube: a missing refresh_token means publish will hard-fail next
            # time regardless of what needs_reauth says, so surface it even if
            # nothing has actually failed yet. Facebook has no refresh_token
            # concept (long-lived page tokens instead) — its flag only ever
            # comes from a real failure caught in publish_video.
            needs_reauth=(a.needs_reauth or (a.platform == "youtube" and not a.refresh_token)),
            persona=a.persona or "",
        )
        for a in accounts
    ]


@router.put("/{account_id}/persona")
def set_persona(account_id: uuid.UUID, data: PersonaRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Saves who narrates this channel's videos. Cleaned the same way the script prompt expects it."""
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    account.persona = persona_service.clean(data.persona)
    db.commit()
    return {"persona": account.persona}


@router.get("/youtube/thumbnail-status")
async def youtube_thumbnail_status(account_id: uuid.UUID | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Pre-flight for the Publish page: can the connected YouTube channel take a custom thumbnail yet?
    {"connected": bool, "can_set_thumbnails": true | false | null (unknown), "detail": str}
    With several channels connected, pass `account_id` for the one being published to (each channel is verified separately);
    without it the first YouTube account is checked, as before."""
    q = db.query(Account).filter(Account.user_id == user.id, Account.platform == "youtube")
    if account_id is not None:
        q = q.filter(Account.id == account_id)
    acct = q.order_by(Account.connected_at).first()
    if acct is None:
        return {"connected": False, "can_set_thumbnails": None, "detail": "no YouTube account connected"}
    try:
        token = await get_valid_google_access_token(db, acct)
    except Exception as e:  # noqa: BLE001  (no refresh token, revoked, ...)
        return {"connected": True, "can_set_thumbnails": None, "detail": "reconnect needed: " + str(e)[:120]}
    import asyncio
    from app.services.youtube_publish import channel_thumbnail_status
    return {"connected": True, **(await asyncio.to_thread(channel_thumbnail_status, token))}


@router.delete("/{account_id}")
def delete_account(account_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    account = db.query(Account).filter(Account.id == account_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your account")
    # PublishJob.account_id is a NOT NULL FK with no cascade — any publish
    # attempt (including a failed one, which is exactly what prompts a
    # disconnect-and-reconnect for a widened OAuth scope) blocks the delete
    # with an IntegrityError otherwise. The job's own history isn't useful
    # once its account is gone, so it goes with it.
    # The stats and audience analyses saved for a published video point at its publish record, so they go first
    # (without this the delete failed with a foreign-key error for any account that had a published video).
    job_ids = [j.id for j in db.query(PublishJob.id).filter(PublishJob.account_id == account_id).all()]
    if job_ids:
        db.query(VideoMetrics).filter(VideoMetrics.publish_job_id.in_(job_ids)).delete(synchronize_session=False)
        db.query(VideoInsight).filter(VideoInsight.publish_job_id.in_(job_ids)).delete(synchronize_session=False)
    db.query(PublishJob).filter(PublishJob.account_id == account_id).delete(synchronize_session=False)
    db.delete(account)
    db.commit()
    return {"status": "disconnected"}


@router.post("/{platform}/connect", response_model=ConnectResponse)
def start_connect(platform: str, user: User = Depends(get_current_user)):
    if platform not in ("youtube", "facebook"):
        raise HTTPException(status_code=400, detail="Unsupported platform")
    if platform == "facebook" and not FACEBOOK_CONFIGURED:
        raise HTTPException(
            status_code=501,
            detail="Facebook publishing is not switched on for this server yet. The site's owner needs to add a Facebook app first; "
                   "YouTube publishing works now.",
        )

    ticket = str(uuid.uuid4())
    redis_client.set(f"link_ticket:{ticket}", str(user.id), ex=LINK_TICKET_TTL)
    return ConnectResponse(redirect_url=f"{BACKEND_BASE_URL}/accounts/{platform}/redirect?ticket={ticket}")


def _consume_ticket(ticket: str) -> str:
    key = f"link_ticket:{ticket}"
    user_id = redis_client.get(key)
    if not user_id:
        raise HTTPException(status_code=400, detail="Link ticket expired or invalid — please try connecting again")
    redis_client.delete(key)
    return user_id


@router.get("/youtube/redirect")
async def youtube_redirect(request: Request, ticket: str):
    user_id = _consume_ticket(ticket)
    request.session["linking_user_id"] = user_id
    redirect_uri = f"{BACKEND_BASE_URL}/accounts/youtube/callback"
    # access_type/prompt must be passed here: as client_kwargs they never reach Google's authorize URL, so no refresh token
    # was ever returned (and every re-login showed "reconnect needed").
    return await oauth.google_youtube.authorize_redirect(
        request, redirect_uri, access_type="offline", prompt="consent", include_granted_scopes="true",
    )


@router.get("/youtube/callback")
async def youtube_callback(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.pop("linking_user_id", None)
    if not user_id:
        raise HTTPException(status_code=400, detail="No pending YouTube connection for this session")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        token = await oauth.google_youtube.authorize_access_token(request)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"YouTube OAuth failed: {str(e)}")

    access_token = token["access_token"]
    expires_at = datetime.fromtimestamp(token["expires_at"], tz=timezone.utc) if token.get("expires_at") else None
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=400, detail=f"Could not fetch YouTube channels: {resp.text}")

    channels = resp.json().get("items", [])
    if not channels:
        raise HTTPException(status_code=400, detail="No YouTube channel found on this Google account")

    for ch in channels:
        existing = db.query(Account).filter(
            Account.user_id == user.id,
            Account.platform == "youtube",
            Account.external_page_id == ch["id"],
        ).first()
        display_name = ch.get("snippet", {}).get("title", "YouTube Channel")
        if existing:
            existing.display_name = display_name
            existing.access_token = access_token
            # Google only returns a refresh_token on first consent (or when
            # forced via prompt=consent) — don't overwrite a previously
            # stored one with a missing value on a routine re-auth.
            existing.refresh_token = token.get("refresh_token") or existing.refresh_token
            existing.token_expires_at = expires_at
            existing.scopes = YOUTUBE_SCOPES
            existing.needs_reauth = False
        else:
            db.add(Account(
                user_id=user.id,
                platform="youtube",
                external_page_id=ch["id"],
                display_name=display_name,
                scopes=YOUTUBE_SCOPES,
                access_token=access_token,
                refresh_token=token.get("refresh_token"),
                token_expires_at=expires_at,
            ))
    db.commit()

    return RedirectResponse(url=f"{FRONTEND_URL}/accounts?connected=youtube")


@router.get("/facebook/redirect")
async def facebook_redirect(request: Request, ticket: str):
    if not FACEBOOK_CONFIGURED:
        raise HTTPException(status_code=501, detail="Facebook is not configured yet")
    user_id = _consume_ticket(ticket)
    request.session["linking_user_id"] = user_id
    redirect_uri = f"{BACKEND_BASE_URL}/accounts/facebook/callback"
    return await oauth.facebook.authorize_redirect(request, redirect_uri)


@router.get("/facebook/callback")
async def facebook_callback(request: Request, db: Session = Depends(get_db)):
    if not FACEBOOK_CONFIGURED:
        raise HTTPException(status_code=501, detail="Facebook is not configured yet")
    user_id = request.session.pop("linking_user_id", None)
    if not user_id:
        raise HTTPException(status_code=400, detail="No pending Facebook connection for this session")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        token = await oauth.facebook.authorize_access_token(request)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Facebook OAuth failed: {str(e)}")

    short_lived_token = token["access_token"]
    async with httpx.AsyncClient(timeout=15) as client:
        # The token authorize_access_token returns is a short-lived (~1-2hr)
        # User token. Exchanging it for a long-lived (~60 day) User token
        # before fetching Page tokens is what makes the resulting Page
        # tokens themselves long-lived/non-expiring — skipping this step is
        # why accounts previously needed reconnecting so often.
        exchange_resp = await client.get("https://graph.facebook.com/v18.0/oauth/access_token", params={
            "grant_type": "fb_exchange_token",
            "client_id": FACEBOOK_APP_ID,
            "client_secret": FACEBOOK_APP_SECRET,
            "fb_exchange_token": short_lived_token,
        })
        if exchange_resp.status_code != 200:
            raise HTTPException(status_code=400, detail=f"Facebook long-lived token exchange failed: {exchange_resp.text}")
        access_token = exchange_resp.json()["access_token"]

        resp = await client.get(
            "https://graph.facebook.com/v18.0/me/accounts",
            params={"access_token": access_token},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=400, detail=f"Could not fetch Facebook pages: {resp.text}")

    pages = resp.json().get("data", [])
    if not pages:
        raise HTTPException(status_code=400, detail="No Facebook Pages found for this account")

    for page in pages:
        existing = db.query(Account).filter(
            Account.user_id == user.id,
            Account.platform == "facebook",
            Account.external_page_id == page["id"],
        ).first()
        if existing:
            existing.display_name = page.get("name", existing.display_name)
            existing.access_token = page.get("access_token", access_token)
            existing.scopes = FACEBOOK_SCOPES
            existing.needs_reauth = False
        else:
            db.add(Account(
                user_id=user.id,
                platform="facebook",
                external_page_id=page["id"],
                display_name=page.get("name", "Facebook Page"),
                scopes=FACEBOOK_SCOPES,
                access_token=page.get("access_token", access_token),
            ))
    db.commit()

    return RedirectResponse(url=f"{FRONTEND_URL}/accounts?connected=facebook")
