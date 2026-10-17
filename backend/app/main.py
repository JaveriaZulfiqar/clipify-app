from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from app.routers import auth, input, script, voice, projects, accounts, preferences, video, pipeline, export, publish, analytics, templates, ws, brand_kits, repurpose, studio, share
from app.services import storage
from app.auth_utils import SECRET_KEY
import os
from dotenv import load_dotenv
load_dotenv()

app = FastAPI(title="Clipify API")


@app.on_event("startup")
def on_startup():
    storage.ensure_bucket()

app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    # The deployed app is HTTPS-only, so there's no reason for this cookie
    # to ever go out over plain HTTP — forcing Secure removes any ambiguity
    # in how browsers treat a SameSite=Lax cookie without it across the
    # redirect round-trip through Google's OAuth consent screen.
    https_only=os.getenv("AUTH_CALLBACK_URL", "").startswith("https://"),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:8080",
        "http://localhost:3000",
    ],
    # The EC2 box has no Elastic IP, so its public IP (and therefore its
    # <ip>.nip.io HTTPS origin) changes every time the instance is stopped
    # and restarted — a hardcoded allow_origins entry would need editing
    # after every restart. Matching any nip.io origin avoids that; it's
    # still scoped to a single DNS suffix we control the cert for, not "*".
    allow_origin_regex=r"https?://[\w.-]+\.nip\.io(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth", tags=["Auth"])
app.include_router(input.router, prefix="/input", tags=["Input"])
app.include_router(script.router, prefix="/script", tags=["Script"])
app.include_router(voice.router, prefix="/voice", tags=["Voice"])
app.include_router(projects.router, prefix="/projects", tags=["Projects"])
app.include_router(accounts.router, prefix="/accounts", tags=["Accounts"])
app.include_router(preferences.router, prefix="/preferences", tags=["Preferences"])
app.include_router(video.router, prefix="/video", tags=["Video"])
app.include_router(pipeline.router, prefix="/pipeline", tags=["Pipeline"])
app.include_router(export.router, prefix="/export", tags=["Export"])
app.include_router(publish.router, prefix="/publish", tags=["Publish"])
app.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])
app.include_router(templates.router, prefix="/templates", tags=["Templates"])
app.include_router(ws.router, prefix="/ws", tags=["WebSocket"])
app.include_router(brand_kits.router, prefix="/brand-kits", tags=["Brand Kits"])
app.include_router(repurpose.router, prefix="/repurpose", tags=["Repurpose"])
app.include_router(studio.router, prefix="/studio", tags=["Studio"])
app.include_router(share.router, prefix="/share", tags=["Share"])

# LangGraph pipeline (Module 8). Optional: if langgraph is not installed the rest of the app still starts.
try:
    from app.routers import graph as graph_router
    app.include_router(graph_router.router, prefix="/graph", tags=["LangGraph pipeline"])
except ImportError as _e:  # pragma: no cover
    import logging as _logging
    _logging.getLogger("uvicorn.error").warning("LangGraph pipeline disabled: %s", _e)

@app.get("/")
def root():
    return {"message": "Clipify API is running"}
