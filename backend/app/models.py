"""app/models.py — SQLAlchemy ORM models (PostgreSQL)."""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String, Text, DateTime, Boolean, Integer, Float,
    ForeignKey, Enum as PgEnum
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
import enum


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ─────────────────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────────────────

class BuildStatus(str, enum.Enum):
    pending    = "pending"
    running    = "running"
    completed  = "completed"
    failed     = "failed"


class AssetType(str, enum.Enum):
    game_logic = "game_logic"   # generated Python
    react_ui   = "react_ui"     # generated TypeScript/React
    world_data = "world_data"   # compiled world JSON


class LogLevel(str, enum.Enum):
    info    = "info"
    success = "success"
    agent   = "agent"
    error   = "error"
    warning = "warning"


# ─────────────────────────────────────────────────────────
# Tables
# ─────────────────────────────────────────────────────────

class GameSession(Base):
    """One RPG game created by a player."""
    __tablename__ = "game_sessions"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    status: Mapped[BuildStatus] = mapped_column(
        PgEnum(BuildStatus, name="build_status"),
        default=BuildStatus.pending, index=True
    )
    config: Mapped[dict]  = mapped_column(JSONB, nullable=False)   # rpgType, heroName, …
    game_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # compiled world
    error_msg: Mapped[str | None]  = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime]   = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime]   = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    logs:   Mapped[list["BuildLog"]]       = relationship("BuildLog",       back_populates="session", cascade="all, delete-orphan")
    assets: Mapped[list["GeneratedAsset"]] = relationship("GeneratedAsset", back_populates="session", cascade="all, delete-orphan")
    state:  Mapped["LiveGameState | None"] = relationship("LiveGameState",  back_populates="session", uselist=False, cascade="all, delete-orphan")


class BuildLog(Base):
    """Streaming build-progress log lines."""
    __tablename__ = "build_logs"

    id: Mapped[int]        = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("game_sessions.id", ondelete="CASCADE"), index=True)
    step: Mapped[str]      = mapped_column(String(100))
    message: Mapped[str]   = mapped_column(Text)
    level: Mapped[LogLevel] = mapped_column(PgEnum(LogLevel, name="log_level"), default=LogLevel.info)
    progress: Mapped[float] = mapped_column(Float, default=0.0)   # 0–100
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped["GameSession"] = relationship("GameSession", back_populates="logs")


class GeneratedAsset(Base):
    """Code assets produced by the AI agents."""
    __tablename__ = "generated_assets"

    id: Mapped[int]         = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("game_sessions.id", ondelete="CASCADE"), index=True)
    asset_type: Mapped[AssetType] = mapped_column(PgEnum(AssetType, name="asset_type"))
    content: Mapped[str]    = mapped_column(Text, nullable=False)
    verified: Mapped[bool]  = mapped_column(Boolean, default=False)
    verify_errors: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped["GameSession"] = relationship("GameSession", back_populates="assets")


class LiveGameState(Base):
    """
    Mutable runtime state for a playing session.
    hero_stats, enemies, chests, player_pos are all stored as JSONB
    so the Python game logic can read/write them efficiently.
    """
    __tablename__ = "live_game_states"

    id: Mapped[int]         = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("game_sessions.id", ondelete="CASCADE"), unique=True)
    hero_stats: Mapped[dict]   = mapped_column(JSONB, nullable=False)
    enemies:    Mapped[list]   = mapped_column(JSONB, nullable=False)
    npcs:       Mapped[list]   = mapped_column(JSONB, nullable=False)
    chests:     Mapped[list]   = mapped_column(JSONB, nullable=False)
    player_pos: Mapped[dict]   = mapped_column(JSONB, nullable=False)
    map_grid:   Mapped[list]   = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    session: Mapped["GameSession"] = relationship("GameSession", back_populates="state")
