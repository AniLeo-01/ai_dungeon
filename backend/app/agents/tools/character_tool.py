"""
Tool 3 — Character Designer: enemies and NPCs.

Tells the AI *what kinds* of characters to build (minion, elite, boss,
guide, trader, lore-keeper) and lets it invent everything else — names,
stats, sprites, dialogue, and loot — to fit the world.
"""

import json
from smolagents import Tool
from .base import llm_json

VALID_SPRITES = {"goblin", "dragon", "skeleton", "boss"}


class CharacterDesignerTool(Tool):
    name        = "character_designer"
    description = (
        "Designs enemies (with stats, sprite type, taunts) and NPCs (with roles and tips). "
        "The AI invents unique names, personalities, stats, and dialogue for each character. "
        "Returns a JSON string with 'enemies' and 'npcs' arrays."
    )
    inputs = {
        "world_json": {"type": "string", "description": "JSON from world_builder"},
        "rpg_type":   {"type": "string", "description": "RPG genre/type"},
    }
    output_type = "string"

    async def forward(self, world_json: str, rpg_type: str) -> str:
        world = json.loads(world_json) if isinstance(world_json, str) else world_json

        data = await llm_json(
            "You are an RPG character designer. Invent unique, thematic characters — "
            "creative names, personalities, battle cries, and dialogue that fit the world. "
            "Do NOT use generic names like 'Goblin' or 'Skeleton'. Every character should "
            "feel like it belongs in this specific world.",
            f"""World: {world.get('worldName', 'Unknown')}
Lore: {world.get('lore', '')}
Faction: {world.get('faction', 'The Enemy')}
Type: {rpg_type}

Design a cast of enemies and NPCs for this world.

ENEMIES — create exactly 5:
  - 2 minions (weak foot-soldiers, cannon fodder)
  - 2 elites (dangerous mid-tier threats)
  - 1 boss (the final challenge — must have "isBoss": true)

For each enemy, invent:
  - A unique thematic name
  - Stats (hp, attack, defense, xp) — scale them so minions are weakest and the boss is strongest
  - A sprite type (MUST be one of: goblin, dragon, skeleton, boss)
  - A thematic loot drop (e.g. "Void Shard", "Plasma Coil", "Frostbitten Fang")
  - An in-character battle taunt

NPCs — create exactly 3:
  - 1 guide (gives quest directions and map hints)
  - 1 trader (talks about gear, items, upgrades)
  - 1 lore-keeper (reveals backstory, faction history, villain motivations)

For each NPC, invent:
  - A unique thematic name
  - A role/title
  - An in-character greeting
  - A useful gameplay tip

Return JSON:
{{
  "enemies": [
    {{"name": "...", "sprite": "goblin|dragon|skeleton|boss", "hp": N, "attack": N, "defense": N, "xp": N, "loot": "...", "taunt": "..."}},
    ...
    // last enemy MUST have "isBoss": true
  ],
  "npcs": [
    {{"name": "...", "role": "...", "greeting": "...", "tip": "..."}},
    ...
  ]
}}

sprite MUST be one of: goblin, dragon, skeleton, boss. Use "boss" for the boss enemy.""",
            max_tokens=1000,
        )

        # ── Validate & sanitize ──────────────────────────────
        enemies = data.get("enemies", [])
        for e in enemies:
            if e.get("sprite") not in VALID_SPRITES:
                e["sprite"] = "boss" if e.get("isBoss") else "goblin"
            _ensure_stat_exists(e)

        npcs = data.get("npcs", [])

        # ── Ensure minimum counts ────────────────────────────
        if len(enemies) < 3:
            enemies = _default_enemies(world)
        if not any(e.get("isBoss") for e in enemies):
            enemies[-1]["isBoss"] = True
            enemies[-1]["sprite"] = "boss"
        if len(npcs) < 2:
            npcs = _default_npcs(world)

        return json.dumps({"enemies": enemies, "npcs": npcs})


def _ensure_stat_exists(enemy: dict):
    """Make sure every stat key exists and is a positive int."""
    for key, fallback in {"hp": 30, "attack": 10, "defense": 5, "xp": 20}.items():
        try:
            val = int(enemy.get(key, fallback))
            enemy[key] = max(1, val)
        except (ValueError, TypeError):
            enemy[key] = fallback


def _default_enemies(world: dict) -> list:
    faction = world.get("faction", "Shadow")
    return [
        {"name": f"{faction} Scout",    "sprite": "goblin",   "hp": 30,  "attack": 9,   "defense": 3,  "xp": 20,  "loot": "Torn Banner",    "taunt": "You shouldn't be here!"},
        {"name": f"{faction} Sentinel",  "sprite": "skeleton", "hp": 55,  "attack": 14,  "defense": 7,  "xp": 45,  "loot": "Dark Shard",     "taunt": "Stand and face me!"},
        {"name": f"{faction} Warden",    "sprite": "dragon",   "hp": 65,  "attack": 16,  "defense": 9,  "xp": 55,  "loot": "Warden's Crest", "taunt": "None shall pass!"},
        {"name": f"{faction} Overlord",  "sprite": "boss",     "hp": 160, "attack": 25,  "defense": 15, "xp": 200, "loot": "Crown of Ruin",  "taunt": "KNEEL BEFORE ME!", "isBoss": True},
    ]


def _default_npcs(world: dict) -> list:
    name = world.get("worldName", "this land")
    return [
        {"name": "Wandering Guide",   "role": "guide",       "greeting": f"Careful, traveller — {name} is treacherous.", "tip": "Defeat the boss to advance to the next chapter."},
        {"name": "Old Trader",         "role": "trader",      "greeting": "Looking for supplies?",                        "tip": "Open every chest — you'll need the potions."},
        {"name": "Lore Keeper",        "role": "lore-keeper", "greeting": "Let me tell you of this place...",              "tip": "The boss grows stronger each chapter. Equip gear from chests."},
    ]
