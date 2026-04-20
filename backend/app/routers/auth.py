from fastapi import APIRouter
router = APIRouter()

@router.get("/login")
def login():
    return {"message": "Google OAuth login endpoint - Javeria"}
