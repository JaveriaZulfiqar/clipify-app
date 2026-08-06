from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from app.routers import auth, input, script, voice
import os
from dotenv import load_dotenv
load_dotenv()

app = FastAPI(title="Clipify API")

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
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth", tags=["Auth"])
app.include_router(input.router, prefix="/input", tags=["Input"])
app.include_router(script.router, prefix="/script", tags=["Script"])
app.include_router(voice.router, prefix="/voice", tags=["Voice"])

@app.get("/")
def root():
    return {"message": "Clipify API is running"}
