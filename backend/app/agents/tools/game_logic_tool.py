"""
Tool 5 — Game Logic Generator
Generates a complete Python module (game_logic.py) containing:
  - Map generation
  - Combat math (damage rolls, XP, level-up)
  - Game state dataclasses
  - All pure functions used by the FastAPI routes
"""

import json
from smolagents import Tool
from .base import llm_code

GAME_LOGIC_SYSTEM = """\
You are an expert Python game developer. Generate a complete, self-contained Python module
for an 8-bit RPG game engine. The code must be syntactically valid Python 3.11+.
Do NOT include any import statements for third-party libraries.
Only use: random, copy, dataclasses, typing, math from the standard library.
Do NOT include if __name__ == '__main__' blocks.
Output ONLY the raw Python code — no markdown, no explanation, no fences.
"""


class GameLogicGeneratorTool(Tool):
    name        = "game_logic_generator"
    description = (
        "Generates a complete Python game logic module (game_logic.py) "
        "tailored to the specific RPG world. Includes map generation, "
        "combat engine, player/enemy state, and all helper functions. "
        "Returns the raw Python source code as a string."
    )
    inputs = {
        "world_json":     {"type": "string", "description": "JSON from world_builder"},
        "char_json":      {"type": "string", "description": "JSON from character_designer"},
        "item_json":      {"type": "string", "description": "JSON from item_forge"},
        "hero_class":     {"type": "string", "description": "warrior | mage | rogue"},
        "previous_code":  {"type": "string", "description": "Previous code that failed verification (optional)", "nullable": True},
        "errors":         {"type": "string", "description": "Errors from previous verification (optional)", "nullable": True},
    }
    output_type = "string"

    async def forward(self, world_json: str, char_json: str, item_json: str, hero_class: str,
                previous_code: str = None, errors: str = None) -> str:
        world = json.loads(world_json) if isinstance(world_json, str) else world_json
        chars = json.loads(char_json)  if isinstance(char_json,  str) else char_json
        items = json.loads(item_json)  if isinstance(item_json,  str) else item_json

        prompt = f"""Generate a Python module called game_logic.py for this RPG:

World: {world.get('worldName')} — {world.get('mainQuest')}
Theme: {world.get('theme', 'dungeon')}
Hero class: {hero_class}
Enemies: {json.dumps([e['name'] for e in chars.get('enemies', [])])}
Starting items: {json.dumps(items.get('startingItems', []))}

The module must export these exact functions and constants:

MAP_WIDTH  = 20
MAP_HEIGHT = 15

def generate_map(theme: str) -> list[list[str]]:
    \"\"\"Procedurally generates a RANDOM 20×15 tile map. Each call should produce a different layout
    using Python's `random` module. Steps:
    1. Fill grid with GRASS
    2. Add WALL borders on all 4 edges
    3. Randomly place 3-5 rooms (rectangles with WALL edges and DUNGEON/themed fill inside)
    4. Punch DOOR openings in room walls (1-2 per room)
    5. Scatter some WATER tiles for decoration
    Valid tiles: GRASS, WALL, WATER, DUNGEON, DOOR, CHEST
    WALL is the ONLY blocking tile. All others are walkable.
    Must include at least one DOOR tile.\"\"\"

PLAYER_START = {{"x": 10, "y": 7}}  # default, but generate_map must ensure this tile is walkable

def roll_player_damage(hero_attack: int, enemy_defense: int) -> int: ...
def roll_ability_damage(ability_damage: int, enemy_defense: int) -> int: ...
def roll_enemy_damage(enemy_attack: int, hero_defense: int) -> int: ...

def apply_victory_rewards(hero: dict, enemy: dict) -> tuple[dict, int, bool]:
    \"\"\"Returns (updated_hero, gold_gained, levelled_up)\"\"\"

def apply_potion(hero: dict, heal: int = 35) -> dict | None:
    \"\"\"Returns updated hero or None if no potion in inventory\"\"\"

def respawn_hero(hero: dict) -> dict:
    \"\"\"Restores full HP\"\"\"

def open_chest(hero: dict, chest: dict) -> dict:
    \"\"\"Adds loot + 25 gold\"\"\"

def build_enemies(char_data: dict) -> list[dict]:
    \"\"\"Builds enemy list. Assigns RANDOM walkable positions (not on WALL).
    Each enemy dict must have: id, name, hp, attack, defense, xp, loot, taunt, isBoss, x, y, currentHp, alive.\"\"\"

def build_npcs(char_data: dict) -> list[dict]:
    \"\"\"Builds NPC list. Assigns RANDOM walkable positions (not on WALL).
    Each NPC dict must have: id, name, role, greeting, tip, x, y.\"\"\"

def build_chests(item_data: dict) -> list[dict]:
    \"\"\"Builds chest list with RANDOM walkable positions.
    Each chest dict must have: x, y, opened (False), loot.\"\"\"

def make_hero_stats(hero_name: str, hero_class: str, item_data: dict) -> dict:
    \"\"\"Returns fresh hero stats dict\"\"\"

Make the code thematic to: {world.get('worldName')}.
Use {world.get('theme', 'dungeon')} theme for map generation.
"""
        # If regenerating after failed verification, include the errors and previous code
        if previous_code and errors:
            prompt += f"""

IMPORTANT — PREVIOUS ATTEMPT FAILED VERIFICATION. You MUST fix these errors:
{errors}

Here is the previous code that failed (fix the errors above, don't repeat them):
```python
{previous_code[:6000]}
```

Generate a COMPLETE fixed version of the module. Do not leave out any functions.
Fix every error listed above."""

        code = await llm_code(GAME_LOGIC_SYSTEM, prompt, max_tokens=4000)
        return code
