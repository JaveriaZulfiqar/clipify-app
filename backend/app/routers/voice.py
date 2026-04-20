from fastapi import APIRouter
router = APIRouter()

@router.post("/generate")
def generate_voice():
    return {"message": "Voice generation endpoint - Javeria"}
