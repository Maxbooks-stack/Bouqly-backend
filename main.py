from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import os

load_dotenv()

from routers.search import router as search_router

app = FastAPI(title="Bouqly API", version="0.1.0")

# CORS — autorise le frontend Vite (dev + prod Vercel)
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:3002",
    "http://localhost:3003",
]
# Ajoute l'URL Vercel depuis les variables d'environnement
if os.getenv("FRONTEND_URL"):
    ALLOWED_ORIGINS.append(os.getenv("FRONTEND_URL"))
# Autorise tous les sous-domaines Vercel pour les previews
ALLOW_ALL = os.getenv("ALLOW_ALL_ORIGINS", "false").lower() == "true"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if ALLOW_ALL else ALLOWED_ORIGINS,
    allow_credentials=not ALLOW_ALL,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "bouqly-api"}
