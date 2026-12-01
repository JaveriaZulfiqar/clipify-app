"""Keeps a linked Google account's access_token valid for long-running use
(publishing, analytics polling) beyond the ~1hr Google access tokens live
for — refreshes via the stored refresh_token when close to expiry, rather
than requiring the user to re-consent through the browser every time.
"""
import os
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.orm import Session

from app.models import Account

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

class GoogleReauthRequired(RuntimeError):
    """Google no longer accepts the saved permission (invalid_grant): the person has to connect the channel again. Typical
    causes: the Google Cloud app is still in "Testing" (refresh tokens then die after 7 days), the person removed Clipify under
    their Google account's permissions, or they changed their password."""


REAUTH_MESSAGE = (
    "YouTube no longer accepts the saved permission for this channel, so Clipify cannot upload for it. "
    "Reconnect the channel on the Accounts page, then publish again."
)

# Refresh a little before actual expiry so a slow upload doesn't start with
# a token that dies mid-request.
REFRESH_MARGIN = timedelta(minutes=5)


async def get_valid_google_access_token(db: Session, account: Account) -> str:
    if account.token_expires_at and account.token_expires_at > datetime.now(timezone.utc) + REFRESH_MARGIN:
        return account.access_token

    if not account.refresh_token:
        raise RuntimeError(
            f"No refresh token stored for account {account.id} — reconnect this account "
            "on the Accounts page to grant offline access (no need to disconnect first)."
        )

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(GOOGLE_TOKEN_URL, data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "refresh_token": account.refresh_token,
            "grant_type": "refresh_token",
        })
    if resp.status_code != 200:
        if "invalid_grant" in resp.text:
            account.needs_reauth = True
            db.commit()
            raise GoogleReauthRequired(REAUTH_MESSAGE)
        raise RuntimeError(f"Google token refresh failed: {resp.text}")

    data = resp.json()
    account.access_token = data["access_token"]
    account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=data.get("expires_in", 3600))
    db.commit()
    return account.access_token
