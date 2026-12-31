import os
from dotenv import load_dotenv

# Load environment variables first
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import chunks, finalize, status, templates
from services.firebase_admin_service import get_init_status as get_firebase_status
from services.llm_client import LLM_PROVIDER, MODEL

app = FastAPI(title="NoteCraft AI Backend (CPU Only)", version="3.0.0")

# Production CORS: never default to permissive wildcard '*'
environment = os.getenv("ENVIRONMENT", "development").strip().lower()
is_production = environment in ("prod", "production")

allowed_origins_raw = os.getenv("ALLOWED_ORIGINS", "")
parsed_origins = [
    o.strip().rstrip("/")
    for o in allowed_origins_raw.split(",")
    if o.strip() and o.strip() != "*"
]

if not parsed_origins:
    if is_production:
        # Strict empty allowlist in production until explicit origins are configured
        allowed_origins = []
    else:
        allowed_origins = [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ]
else:
    allowed_origins = parsed_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=bool(allowed_origins),
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

app.include_router(chunks.router,    tags=["Chunks"])
app.include_router(finalize.router,  tags=["Finalize"])
app.include_router(status.router,    tags=["Status"])
app.include_router(templates.router, tags=["Templates"])

OUTPUTS_DIR = os.path.realpath(os.path.join(os.path.dirname(__file__), "outputs"))
os.makedirs(OUTPUTS_DIR, exist_ok=True)
# Note: /outputs is NOT mounted via StaticFiles so all downloads pass through
# authenticated, owner-verified GET /outputs/{filename} in routers/status.py.

@app.get("/")
async def root():
    return {
        "status": "NoteCraft AI Backend is running (CPU Only)",
        "stt_provider": os.getenv("STT_PROVIDER", "groq"),
        "llm_provider": os.getenv("LLM_PROVIDER", LLM_PROVIDER),
        "llm_model": os.getenv("LLM_MODEL", MODEL),
    }

@app.get("/health")
async def health():
    return {
        "status": "ok"
    }

@app.get("/config-status")
async def config_status():
    stt_url = os.getenv("STT_API_URL", "")
    llm_url = os.getenv("LLM_API_URL") or os.getenv("LLM_URL", "")
    return {
        "status": "ok",
        "stt_provider": os.getenv("STT_PROVIDER", "groq"),
        "stt_configured": bool(stt_url),
        "llm_provider": os.getenv("LLM_PROVIDER", LLM_PROVIDER),
        "llm_configured": bool(llm_url),
        "llm_model": os.getenv("LLM_MODEL", MODEL),
        "firebase": get_firebase_status(),
    }