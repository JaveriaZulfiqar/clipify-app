from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from app.routers import auth, input, script, voice, projects, accounts, preferences, video, pipeline
from app.services import storage
import os
from dotenv import load_dotenv
load_dotenv()

app = FastAPI(title="Clipify API")


@app.on_event("startup")
def on_startup():
    storage.ensure_bucket()

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "clipify_secret_key")
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:8080",
        "http://localhost:3000",
        "http://3.108.221.173.nip.io",
        "http://3.108.221.173.nip.io:8080",
        "http://15.206.209.101",
        "http://15.206.209.101:8080",
        "https://15.206.209.101.nip.io",
    ],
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

@app.get("/")
def root():
    return {"message": "Clipify API is running"}
