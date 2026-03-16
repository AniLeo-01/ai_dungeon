"""
routers/hero.py
POST /api/hero/generate — AI-generate a unique hero class for the given RPG type
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas import HeroGenerateRequest
from app.agents.tools.base import llm_json

router = APIRouter(prefix="/api/hero", tags=["hero"])


@router.post("/generate")
async def generate_hero_class(body: HeroGenerateRequest):
    """Generate a unique hero class with stats tailored to the RPG type."""
    result = await llm_json(
        "You are an RPG game designer. Generate a unique, creative hero class for the given RPG type. "
        "Return ONLY valid JSON with these exact keys: "
        "className (string, 1-2 words, title case), "
        "color (hex color string like #ff6b35 that fits the class theme), "
        "attack (int 5-30), defense (int 3-25), hp (int 50-150), mp (int 10-120), "
        "label (short stat summary like 'STR+3 WIS+2', max 15 chars). "
        "Make the class thematic and unique — avoid generic warrior/mage/rogue.",
        f"RPG type: {body.rpgType}. Generate one creative hero class.",
    )

    # Validate and provide defaults
    defaults = {
        "className": "Wanderer",
        "color": "#4ade80",
        "attack": 14,
        "defense": 10,
        "hp": 90,
        "mp": 50,
        "label": "BAL+2 END+2",
    }
    if not isinstance(result, dict):
        return defaults

    out = {}
    out["className"] = str(result.get("className", defaults["className"]))[:30]
    out["color"] = str(result.get("color", defaults["color"]))
    if not out["color"].startswith("#") or len(out["color"]) not in (4, 7):
        out["color"] = defaults["color"]
    out["attack"] = _clamp(result.get("attack", defaults["attack"]), 5, 30)
    out["defense"] = _clamp(result.get("defense", defaults["defense"]), 3, 25)
    out["hp"] = _clamp(result.get("hp", defaults["hp"]), 50, 150)
    out["mp"] = _clamp(result.get("mp", defaults["mp"]), 10, 120)
    out["label"] = str(result.get("label", defaults["label"]))[:15]

    return out


def _clamp(val, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(val)))
    except (ValueError, TypeError):
        return (lo + hi) // 2
