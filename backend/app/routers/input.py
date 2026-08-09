from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
import httpx
from bs4 import BeautifulSoup

from app.dependencies import get_current_user
from app.models import User

router = APIRouter()


class TextInputRequest(BaseModel):
    topic: str
    platform: str
    tone: str
    speed: str


class URLInputRequest(BaseModel):
    url: str
    platform: str
    tone: str
    speed: str


@router.get("/health")
def health_check():
    return {"status": "ok", "module": "input"}


@router.get("/test")
def test_endpoint():
    return {"message": "Input module is working"}


@router.post("/submit-text")
def submit_text(request: TextInputRequest, user: User = Depends(get_current_user)):
    if not request.topic.strip():
        raise HTTPException(status_code=400, detail="Topic cannot be empty")
    
    return {
        "status": "success",
        "source": "text",
        "content": request.topic,
        "platform": request.platform,
        "tone": request.tone,
        "speed": request.speed
    }


@router.post("/submit-url")
async def submit_url(request: URLInputRequest, user: User = Depends(get_current_user)):
    if not request.url.strip():
        raise HTTPException(status_code=400, detail="URL cannot be empty")
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(request.url)
            response.raise_for_status()
            
        soup = BeautifulSoup(response.text, "html.parser")
        
        for tag in soup(["script", "style"]):
            tag.decompose()
        
        text = soup.get_text(separator=" ", strip=True)
        content = text[:3000]
        
        return {
            "status": "success",
            "source": "url",
            "content": content,
            "platform": request.platform,
            "tone": request.tone,
            "speed": request.speed
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not fetch URL: {str(e)}")
