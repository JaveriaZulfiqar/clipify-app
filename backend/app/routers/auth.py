import os
import httpx
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, JSONResponse
from authlib.integrations.starlette_client import OAuth
from jose import jwt, JWTError

# Load .env explicitly from project root
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))

router = APIRouter()

GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
SECRET_KEY           = os.getenv("SECRET_KEY", "clipify_secret_key")
ALGORITHM            = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

oauth = OAuth()
oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


@router.get("/login")
async def login(request: Request):
    redirect_uri = os.getenv("AUTH_CALLBACK_URL", "http://localhost:8000/auth/callback")
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/callback")
async def callback(request: Request):
    try:
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get("userinfo")
        if not user_info:
            raise HTTPException(status_code=400, detail="Could not get user info")

        access_token = create_access_token({
            "sub":     user_info["sub"],
            "email":   user_info["email"],
            "name":    user_info["name"],
            "picture": user_info.get("picture", ""),
        })

        frontend_url = f"{os.getenv('FRONTEND_URL', 'http://localhost:8080')}/auth/success?token={access_token}"
        return RedirectResponse(url=frontend_url)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OAuth callback failed: {str(e)}")


@router.get("/me")
async def get_current_user(request: Request):
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=401, detail="No token provided")
    payload = verify_token(token)
    return {
        "email":   payload.get("email"),
        "name":    payload.get("name"),
        "picture": payload.get("picture"),
    }


@router.get("/logout")
async def logout():
    return JSONResponse({"message": "Logged out successfully"})


@router.get("/health")
def health():
    return {"status": "ok", "module": "auth"}
