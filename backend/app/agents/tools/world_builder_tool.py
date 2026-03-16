"""Tool 1 — World Builder: generates world lore, quest, factions."""

import json
from smolagents import Tool
from .base import llm_json


class WorldBuilderTool(Tool):
    name        = "world_builder"
    description = (
        "Generates the RPG world: name, lore, main quest, locations, villain faction, "
        "and map theme. Returns a JSON string."
    )
    inputs = {
        "rpg_type":   {"type": "string", "description": "Genre/type of RPG (e.g. 'Fantasy RPG')"},
        "storyboard": {"type": "string", "description": "Player's story premise (may be empty)"},
    }
    output_type = "string"

    async def forward(self, rpg_type: str, storyboard: str) -> str:
        data = await llm_json(
            "You are a game world-builder agent. Create vivid, internally consistent RPG universes.",
            f"""RPG Type: {rpg_type}
Story premise: {storyboard or "A hero rises to save the realm from darkness"}

Return JSON with exactly these keys:
{{
  "worldName": "evocative world name",
  "lore": "2-3 sentence atmospheric world description",
  "mainQuest": "single sentence main quest objective",
  "locations": ["loc1", "loc2", "loc3"],
  "faction": "villain faction name",
  "theme": "dungeon"
}}
theme must be exactly the word dungeon or forest.""",
            max_tokens=600,
        )
        # Provide safe defaults
        defaults = {
            "worldName": "Eldoria",
            "lore": "A realm of shadow and legend where darkness spreads.",
            "mainQuest": "Defeat the ancient evil and restore light to the land.",
            "locations": ["The Dark Keep", "Whispering Forest", "Ancient Ruins"],
            "faction": "The Shadow Council",
            "theme": "dungeon",
        }
        defaults.update({k: v for k, v in data.items() if v})
        return json.dumps(defaults)
