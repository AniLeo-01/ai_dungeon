"""Tool 2 — Story Writer: 3-chapter quest narrative."""

import json
from smolagents import Tool
from .base import llm_json


class StoryWriterTool(Tool):
    name        = "story_writer"
    description = (
        "Writes a 3-chapter RPG story with objectives and hints, "
        "an opening narrative, and a victory message. Returns JSON string."
    )
    inputs = {
        "world_json": {"type": "string", "description": "JSON string from world_builder tool"},
        "hero_name":  {"type": "string", "description": "Player's hero name"},
        "hero_class": {"type": "string", "description": "Hero class: warrior | mage | rogue"},
    }
    output_type = "string"

    async def forward(self, world_json: str, hero_name: str, hero_class: str) -> str:
        world = json.loads(world_json) if isinstance(world_json, str) else world_json
        data  = await llm_json(
            "You are a narrative designer writing cinematic RPG story chapters.",
            f"""World: {json.dumps(world)}
Hero: {hero_name} ({hero_class})

Return JSON:
{{
  "intro": "2-sentence opening narrative for the hero",
  "chapters": [
    {{"title": "Ch title", "objective": "clear goal", "hint": "gameplay hint"}},
    {{"title": "Ch title", "objective": "clear goal", "hint": "gameplay hint"}},
    {{"title": "Ch title", "objective": "clear goal", "hint": "gameplay hint"}}
  ],
  "victory": "2-sentence victory message"
}}""",
            max_tokens=700,
        )
        defaults = {
            "intro": f"{hero_name} the {hero_class} stands at the gates of destiny.",
            "chapters": [
                {"title": "The First Trial",   "objective": "Find the ancient map",    "hint": "Check the old ruins"},
                {"title": "The Dark Guardian", "objective": "Defeat the guardian",      "hint": "Use your special abilities"},
                {"title": "Final Reckoning",   "objective": "Claim the legendary relic","hint": "The boss holds the key"},
            ],
            "victory": "The realm is saved! Your legend will be told for ages.",
        }
        defaults.update({k: v for k, v in data.items() if v})
        return json.dumps(defaults)
