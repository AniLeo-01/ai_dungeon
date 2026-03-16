"""
app/main.py — FastAPI application entry point.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config   import settings
from app.database import create_all_tables
from app.routers  import build, game, hero


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create DB tables on startup (idempotent)."""
    await create_all_tables()
    yield


app = FastAPI(
    title="DungeonForge API",
    description="AI-powered 8-bit RPG game builder — smolagents + FastAPI + PostgreSQL",
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────
app.include_router(build.router)
app.include_router(game.router)
app.include_router(hero.router)


# ── Health check ─────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok", "service": "dungeonforge-api"}
