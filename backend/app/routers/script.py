from fastapi import APIRouter
router = APIRouter()

@router.post("/generate")
def generate_script():
    return {"message": "Script generation endpoint - Javeria"}
