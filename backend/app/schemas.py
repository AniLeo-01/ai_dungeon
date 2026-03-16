"""app/schemas.py — Pydantic v2 request/response schemas."""

from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field
from datetime import datetime


# ─── Build request ───────────────────────────────────────

class CustomHeroStats(BaseModel):
    attack:  int = Field(..., ge=5,  le=30)
    defense: int = Field(..., ge=3,  le=25)
    hp:      int = Field(..., ge=50, le=150)
    mp:      int = Field(..., ge=10, le=120)


class HeroGenerateRequest(BaseModel):
    rpgType: str = Field(default="Fantasy RPG")


class BuildRequest(BaseModel):
    rpgType:     str = Field(..., min_length=1)
    storyboard:  str = Field(default="")
    heroName:    str = Field(..., min_length=1)
    heroClass:   str = Field(default="warrior")
    customStats: CustomHeroStats | None = Field(default=None)


# ─── Session responses ───────────────────────────────────

class SessionOut(BaseModel):
    id:         str
    status:     str
    config:     dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class BuildLogOut(BaseModel):
    step:       str
    message:    str
    level:      str
    progress:   float
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Game state schemas ──────────────────────────────────

class MoveRequest(BaseModel):
    dx: int = Field(..., ge=-1, le=1)
    dy: int = Field(..., ge=-1, le=1)


class AttackRequest(BaseModel):
    enemyId:      int
    abilityIndex: int = Field(default=-1, ge=-1)


class PotionRequest(BaseModel):
    enemyId: int


class UseItemRequest(BaseModel):
    itemIndex: int = Field(..., ge=0)


class UnequipRequest(BaseModel):
    slot: str = Field(..., pattern="^(weapon|armor|accessory)$")


class DialogueRequest(BaseModel):
    npcId: int


# ─── Asset response ──────────────────────────────────────

class AssetOut(BaseModel):
    asset_type:    str
    content:       str
    verified:      bool
    verify_errors: str | None
    created_at:    datetime

    model_config = {"from_attributes": True}
