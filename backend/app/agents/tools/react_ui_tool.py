"""
Tool 6 — React UI Generator
Generates a complete TypeScript/React game component (GeneratedGame.tsx).
The component renders the full 8-bit RPG in the browser using canvas + React state.
"""

import json
from smolagents import Tool
from .base import llm_code

REACT_UI_SYSTEM = """\
You are an expert TypeScript/React game developer specialising in 8-bit pixel-art games.
Generate a COMPLETE, self-contained React TypeScript functional component.

STRICT RULES:
1. The file must be valid TypeScript/TSX that compiles with strict mode.
2. Use ONLY React (useState, useEffect, useRef, useCallback) — no external game libraries.
3. Render ALL graphics on an HTML5 Canvas element using 2D context.
4. The component receives one prop: gameData (typed as GameData).
5. Export the component as: export default function GeneratedGame({ gameData }: { gameData: GameData })
6. Include the GameData type definition at the top.
7. ALL game state (hero, enemies, map, combat) lives in React useState hooks.
8. The canvas must be 600×450 pixels and draw the tile map + sprites every animation frame.
9. Draw 8-bit pixel sprites as small coloured rectangles on the canvas (no images).
10. Include keyboard (WASD/arrows) and on-screen D-pad buttons.
11. Combat must be turn-based with an attack button and ability buttons.
12. Show HUD (HP/MP/XP bars) above the canvas.
13. The component must be 100% standalone — no imports except React.
Output ONLY the raw TSX source — no markdown, no backticks, no explanation.
"""


class ReactUIGeneratorTool(Tool):
    name        = "react_ui_generator"
    description = (
        "Generates a complete TypeScript/React game component (GeneratedGame.tsx) "
        "that renders the full 8-bit RPG on an HTML5 canvas. "
        "Returns the raw TSX source code as a string."
    )
    inputs = {
        "world_json":    {"type": "string", "description": "JSON from world_builder"},
        "story_json":    {"type": "string", "description": "JSON from story_writer"},
        "char_json":     {"type": "string", "description": "JSON from character_designer"},
        "item_json":     {"type": "string", "description": "JSON from item_forge"},
        "intro_text":    {"type": "string", "description": "Opening narrative text"},
        "hero_name":     {"type": "string", "description": "Hero's name"},
        "hero_class":    {"type": "string", "description": "warrior | mage | rogue"},
        "previous_code": {"type": "string", "description": "Previous code that failed verification (optional)", "nullable": True},
        "errors":        {"type": "string", "description": "Errors from previous verification (optional)", "nullable": True},
    }
    output_type = "string"

    async def forward(
        self, world_json: str, story_json: str, char_json: str,
        item_json: str, intro_text: str, hero_name: str, hero_class: str,
        previous_code: str = None, errors: str = None,
    ) -> str:
        world = json.loads(world_json) if isinstance(world_json, str) else world_json
        story = json.loads(story_json) if isinstance(story_json, str) else story_json
        chars = json.loads(char_json)  if isinstance(char_json,  str) else char_json
        items = json.loads(item_json)  if isinstance(item_json,  str) else item_json

        hero_colors = {"warrior": "#4ade80", "mage": "#a855f7", "rogue": "#fbbf24"}
        hero_color  = hero_colors.get(hero_class, "#4ade80")

        enemies_summary = [
            {"name": e["name"], "hp": e["hp"], "attack": e["attack"],
             "defense": e["defense"], "xp": e["xp"], "loot": e.get("loot", ""),
             "isBoss": e.get("isBoss", False), "taunt": e.get("taunt", "Prepare to die!")}
            for e in chars.get("enemies", [])
        ]

        prompt = f"""Generate a complete TypeScript/React game component for this RPG:

WORLD: {world.get('worldName')} — {world.get('lore', '')}
MAIN QUEST: {world.get('mainQuest')}
MAP THEME: {world.get('theme', 'dungeon')}
INTRO TEXT: {intro_text}

HERO: {hero_name} the {hero_class} (color: {hero_color})
  - warrior: ATK 18 DEF 12 | mage: ATK 12 DEF 6 | rogue: ATK 15 DEF 9
  - Starting items: {json.dumps(items.get('startingItems', ['Health Potion', 'Iron Sword']))}
  - Abilities: {json.dumps(items.get('abilities', []))}

ENEMIES (place at positions [(3,5),(14,3),(8,11),(16,8)], boss at (10,3)):
{json.dumps(enemies_summary, indent=2)}

NPCs (place at [(17,12),(2,12)]):
{json.dumps([{'name': n['name'], 'role': n['role'], 'tip': n.get('tip','')} for n in chars.get('npcs', [])], indent=2)}

STORY CHAPTERS:
{json.dumps(story.get('chapters', []), indent=2)}

MAP: 20×15 tile grid. Tile types and WALKABILITY:
  GRASS(bg:#14532d)   — WALKABLE
  WALL(bg:#44403c)    — BLOCKED (only tile that blocks movement)
  WATER(bg:#1e3a5f)   — WALKABLE (slow movement flavor text only)
  DUNGEON(bg:#1c1917) — WALKABLE
  DOOR(bg:#92400e)    — WALKABLE (player passes through doors freely)
  CHEST(bg:#1c1917,yellow ◈) — WALKABLE (triggers chest loot on entry)

CRITICAL MOVEMENT RULE: The ONLY tile that blocks movement is WALL.
All other tiles (GRASS, WATER, DUNGEON, DOOR, CHEST) are walkable.
The movement check must be: `if (tile !== 'WALL') {{ allow move }}`
Do NOT use a whitelist like `tile === 'GRASS'` — use a blacklist: `tile !== 'WALL'`.

Theme is '{world.get('theme','dungeon')}' — use appropriate layout.
Player starts at (10,7). Chests at [(4,7),(16,4),(9,13)].

CANVAS RENDERING REQUIREMENTS:
- Draw each tile as a 30×30 pixel rectangle with its background color.
- Draw hero as a small green square (or class color) with a pixel-art pattern.
- Draw enemies as red pixel-art figures.
- Draw NPCs as blue figures.
- Draw chests as yellow diamonds.
- Run at ~30fps using requestAnimationFrame.
- Show floating damage numbers when combat happens.
- Animate the player sprite with a simple idle bob.

The GameData type must be:
interface GameData {{
  world: {{ worldName: string; mainQuest: string; lore: string; theme: string }};
  story: {{ intro: string; chapters: Array<{{ title: string; objective: string; hint: string }}>; victory: string }};
  heroStats: {{
    name: string; class: string; hp: number; maxHp: number;
    mp: number; maxMp: number; attack: number; defense: number;
    level: number; xp: number; xpToNext: number; gold: number;
    inventory: string[]; abilities: Array<{{ name: string; cost: number; damage: number; description: string }}>;
    chapter: number;
  }};
  enemies: Array<{{ id: number; name: string; sprite: string; hp: number; attack: number;
    defense: number; xp: number; loot: string; taunt: string; isBoss?: boolean;
    x: number; y: number; currentHp: number; alive: boolean }}>;
  npcs: Array<{{ id: number; name: string; role: string; greeting: string; tip: string; x: number; y: number }}>;
  chests: Array<{{ x: number; y: number; opened: boolean; loot: string }}>;
  map: string[][];
  playerPos: {{ x: number; y: number }};
}}

Make it thematic and immersive for the world of {world.get('worldName')}.
The component must be fully functional, error-free, and playable.
"""
        # If regenerating after failed verification, include the errors and previous code
        if previous_code and errors:
            prompt += f"""

IMPORTANT — PREVIOUS ATTEMPT FAILED VERIFICATION. You MUST fix these errors:
{errors}

Here is the previous code that failed (fix the errors above, don't repeat them):
```tsx
{previous_code[:8000]}
```

Generate a COMPLETE fixed version of the component. Do not leave out any functionality.
Fix every error listed above."""

        code = await llm_code(REACT_UI_SYSTEM, prompt, max_tokens=6000)
        return code
