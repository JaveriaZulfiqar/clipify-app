# CLIPIFY
AI-assisted short-form video creation platform.

## Team & Module Ownership
- Javeria Zulfiqar (SP23-BCS-034)
  - Module 2: Multimedia Input Ingestion
  - Module 4: Voice and Audio Production

- Ahsan Ali Abbas (SP23-BCS-009)
  - Module 1: User Authentication and Workspace Management
  - Module 3: Script Generation Engine

## Setup

### Backend
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## API Docs
Visit http://localhost:8000/docs after starting the backend.
