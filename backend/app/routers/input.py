from fastapi import APIRouter
router = APIRouter()

@router.post("/submit")
def submit_input():
    return {"message": "Input ingestion endpoint - Javeria"}
