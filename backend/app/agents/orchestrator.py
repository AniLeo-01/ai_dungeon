"""
agents/orchestrator.py
─────────────────────────────────────────────────────────────
DungeonForge Orchestrator Agent (smolagents-powered)

Architecture:
  • A smolagents ToolCallingAgent acts as the top-level coordinator.
  • 7 specialised Tool subclasses are registered with the agent.
  • The orchestrator calls tools in a deterministic pipeline so we can
    stream granular progress events back to the SSE endpoint.
  • Code-generation steps use the tools for AI calls; verification uses
    CodeVerifierTool which auto-fixes errors via a second LLM pass.
  • The final compiled game artifact is stored in PostgreSQL.
─────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import asyncio
import json
import types
import os
from dataclasses import dataclass
from typing import Any

from smolagents import ToolCallingAgent, LiteLLMModel

from app.agents.tools import (
    WorldBuilderTool,
    StoryWriterTool,
    CharacterDesignerTool,
    ItemForgeTool,
    GameLogicGeneratorTool,
    ReactUIGeneratorTool,
    CodeVerifierTool,
    MapBuilderTool,
)
from app.agents.tools.base import llm_text
from app.config import settings


# ─────────────────────────────────────────────────────────
# Progress event dataclass
# ─────────────────────────────────────────────────────────

@dataclass
class ProgressEvent:
    step:     str
    message:  str
    level:    str = "info"      # info | success | agent | error | warning
    progress: float = 0.0       # 0–100


# ─────────────────────────────────────────────────────────
# Orchestrator
# ─────────────────────────────────────────────────────────

class GameOrchestrator:
    """
    Coordinates all 7 smolagents tools to build a complete RPG game.
    Yields ProgressEvent objects via an asyncio Queue so the SSE
    router can stream real-time build logs to the browser.
    """

    def __init__(self):
        # ── Propagate API keys so LiteLLM's env-var lookup works ──────────
        if settings.anthropic_api_key:
            os.environ["ANTHROPIC_API_KEY"] = settings.anthropic_api_key
        if settings.openai_api_key:
            os.environ["OPENAI_API_KEY"] = settings.openai_api_key

        # ── Build LiteLLMModel for the smolagents ToolCallingAgent ─────────
        # Uses the same provider/model/base_url resolved by settings so that
        # the orchestrator's reasoning calls hit the same endpoint as the
        # individual tool helpers in base.py.
        litellm_kwargs: dict = {
            "model_id": settings.litellm_model_id,
            "api_key":  settings.resolved_api_key or "dummy-key",
        }

        # For custom endpoints (Ollama, vLLM …) LiteLLM needs api_base.
        # For Anthropic/OpenAI the base URL is baked into litellm_model_id.
        if settings.llm_provider == "custom" or settings.llm_base_url:
            litellm_kwargs["api_base"] = settings.resolved_base_url

        self._model = LiteLLMModel(**litellm_kwargs)

        # Instantiate all tools
        self._world_tool    = WorldBuilderTool()
        self._story_tool    = StoryWriterTool()
        self._char_tool     = CharacterDesignerTool()
        self._item_tool     = ItemForgeTool()
        self._logic_tool    = GameLogicGeneratorTool()
        self._ui_tool       = ReactUIGeneratorTool()
        self._verifier_tool = CodeVerifierTool()
        self._map_tool      = MapBuilderTool()

        # ToolCallingAgent with full tool set for complex reasoning steps
        self._agent = ToolCallingAgent(
            tools=[
                self._world_tool, self._story_tool, self._char_tool,
                self._item_tool,  self._logic_tool, self._ui_tool,
                self._verifier_tool, self._map_tool,
            ],
            model=self._model,
            max_steps=12,
        )

    # ── Public entry point ────────────────────────────────

    async def build_game(
        self,
        config: dict,
        queue: asyncio.Queue,
    ) -> dict:
        """
        Run the full build pipeline.
        Puts ProgressEvent objects onto `queue` as work proceeds.
        Returns the final compiled game dict on success,
        or raises on unrecoverable failure.
        """
        emit = self._make_emitter(queue)

        rpg_type   = config.get("rpgType",   "Fantasy RPG")
        storyboard = config.get("storyboard", "")
        hero_name  = config.get("heroName",   "Hero")
        hero_class = config.get("heroClass",  "warrior")

        ctx: dict[str, Any] = {}

        try:
            # ── Step 1: World Builder ────────────────────
            await emit("world_builder", "🌍 Agent 1 — World Builder initialising…", "agent", 5)
            world_json = await self._world_tool.forward(rpg_type, storyboard)
            ctx["world"] = json.loads(world_json)
            await emit("world_builder",
                       f"✅ World created: {ctx['world'].get('worldName', 'Unknown')}",
                       "success", 15)

            # ── Steps 2-4: Story, Characters, Items (concurrent) ──
            await emit("story_writer",  "✍️  Agent 2 — Story Writer activating…",    "agent", 18)
            await emit("char_designer", "🎭 Agent 3 — Character Designer online…",  "agent", 18)
            await emit("item_forge",    "⚒️  Agent 4 — Item Forge running…",         "agent", 18)

            story_json, char_json, item_json = await asyncio.gather(
                self._story_tool.forward(world_json, hero_name, hero_class),
                self._char_tool.forward(world_json, rpg_type),
                self._item_tool.forward(hero_class, rpg_type),
            )

            ctx["story"] = json.loads(story_json)
            await emit("story_writer", "✅ Story chapters written!", "success", 35)

            ctx["chars"] = json.loads(char_json)
            n_enemies = len(ctx["chars"].get("enemies", []))
            n_npcs    = len(ctx["chars"].get("npcs", []))
            await emit("char_designer",
                       f"✅ {n_enemies} enemies + {n_npcs} NPCs created!",
                       "success", 42)

            ctx["items"] = json.loads(item_json)
            await emit("item_forge", "✅ Items and abilities forged!", "success", 52)

            # ── Step 5: Scene Director ───────────────────
            await emit("scene_director", "🎬 Agent 5 — Scene Director composing intro…", "agent", 54)
            intro_text = await llm_text(
                "You are an RPG scene director. Write dramatic opening text in under 3 sentences.",
                f"Hero: {hero_name} the {hero_class}. "
                f"World: {ctx['world'].get('worldName')}. "
                f"Quest: {ctx['world'].get('mainQuest')}.",
                300,
            )
            ctx["intro"] = intro_text
            await emit("scene_director", "✅ Opening scene scripted!", "success", 60)

            # ── Step 6: Game Logic Generator (with verify-regenerate loop) ──
            max_attempts = 3
            await emit("game_logic", "🐍 Agent 6 — Python Game Logic Generator…", "agent", 62)
            logic_valid = False
            prev_logic_code = None
            prev_logic_errors = None
            for attempt in range(1, max_attempts + 1):
                if attempt > 1:
                    await emit("game_logic",
                               f"🔄 Regenerating Python logic with error feedback (attempt {attempt}/{max_attempts})…",
                               "warning", 64)
                raw_logic = await self._logic_tool.forward(
                    world_json, char_json, item_json, hero_class,
                    prev_logic_code, prev_logic_errors,
                )
                await emit("game_logic", "🔍 Verifying Python game logic…", "info", 68)
                logic_result_json = await self._verifier_tool.forward(
                    raw_logic, "python", "RPG game logic module"
                )
                logic_result = json.loads(logic_result_json)
                ctx["game_logic_code"] = logic_result["fixed_code"]

                if logic_result["valid"]:
                    logic_valid = True
                    if logic_result.get("auto_fixed"):
                        await emit("game_logic", "🔧 Auto-fixed Python errors", "warning", 72)
                    await emit("game_logic", "✅ Python game logic verified!", "success", 74)
                    break
                else:
                    error_list = logic_result["errors"]
                    error_summary = error_list[:5]
                    prev_logic_code = logic_result["fixed_code"]
                    prev_logic_errors = "\n".join(f"- {e}" for e in error_list)
                    await emit("game_logic",
                               f"⚠️  Verification failed ({len(error_list)} errors): {error_summary[0] if error_summary else 'unknown'}",
                               "warning", 70)

            if not logic_valid:
                await emit("game_logic",
                           f"⚠️  Using best-effort logic after {max_attempts} attempts",
                           "warning", 74)

            # ── Step 7: React UI Generator (with verify-regenerate loop) ──
            await emit("react_ui", "⚛️  Agent 7 — TypeScript/React UI Generator…", "agent", 76)
            ui_valid = False
            prev_ui_code = None
            prev_ui_errors = None
            for attempt in range(1, max_attempts + 1):
                if attempt > 1:
                    await emit("react_ui",
                               f"🔄 Regenerating React UI with error feedback (attempt {attempt}/{max_attempts})…",
                               "warning", 78)
                raw_ui = await self._ui_tool.forward(
                    world_json, story_json, char_json, item_json,
                    intro_text, hero_name, hero_class,
                    prev_ui_code, prev_ui_errors,
                )
                await emit("react_ui", "🔍 Verifying TypeScript/React component…", "info", 85)
                ui_result_json = await self._verifier_tool.forward(
                    raw_ui, "typescript", "8-bit RPG React component"
                )
                ui_result = json.loads(ui_result_json)
                ctx["react_ui_code"] = ui_result["fixed_code"]

                if ui_result["valid"]:
                    ui_valid = True
                    if ui_result.get("auto_fixed"):
                        await emit("react_ui", "🔧 Auto-fixed TypeScript errors", "warning", 90)
                    await emit("react_ui", "✅ React UI component verified!", "success", 92)
                    break
                else:
                    error_list = ui_result["errors"]
                    error_summary = error_list[:5]
                    prev_ui_code = ui_result["fixed_code"]
                    prev_ui_errors = "\n".join(f"- {e}" for e in error_list)
                    await emit("react_ui",
                               f"⚠️  Verification failed ({len(error_list)} errors): {error_summary[0] if error_summary else 'unknown'}",
                               "warning", 88)

            if not ui_valid:
                await emit("react_ui",
                           f"⚠️  Using best-effort UI after {max_attempts} attempts",
                           "warning", 92)

            # ── Step 8: Map Builder (verified connectivity) ──
            await emit("map_builder", "🗺️  Agent 8 — Map Builder generating verified map…", "agent", 93)
            n_enemies = len(ctx["chars"].get("enemies", []))
            n_npcs = len(ctx["chars"].get("npcs", []))
            n_chests = max(len(ctx["items"].get("chestLoot", [])), 3)
            map_result_json = self._map_tool.forward(
                ctx["world"].get("theme", "dungeon"),
                n_enemies, n_npcs, n_chests,
            )
            ctx["verified_map"] = json.loads(map_result_json)
            walkable = ctx["verified_map"].get("walkableTileCount", 0)
            await emit("map_builder",
                       f"✅ Map built & verified — {walkable} reachable tiles, all entities connected!",
                       "success", 96)

            # ── Step 9: State Assembly ─────────────────────
            await emit("assembler", "🔧 Agent 9 — State Assembler…", "agent", 97)
            custom_stats = config.get("customStats")
            compiled = self._assemble_game(ctx, hero_name, hero_class, custom_stats)
            await emit("assembler",
                       f"✅ Game assembled — {len(compiled['enemies'])} enemies placed!",
                       "success", 99)

            await emit("done", "🎮 All agents complete — game compiled successfully!", "success", 100)
            compiled["game_logic_code"] = ctx["game_logic_code"]
            compiled["react_ui_code"]   = ctx["react_ui_code"]
            return compiled

        except Exception as exc:
            await emit("error", f"❌ Build failed: {exc}", "error", 100)
            raise

    # ── Internal assembly ─────────────────────────────────

    def _assemble_game(self, ctx: dict, hero_name: str, hero_class: str,
                       custom_stats: dict | None = None) -> dict:
        """
        Assemble the final game state using the verified map from MapBuilderTool
        and entity data from other tools.
        custom_stats: optional dict with attack, defense, hp, mp overrides.
        """
        from app.agents.fallback_mapgen import _normalize_string_item

        # Use the verified map and positions from MapBuilderTool
        verified = ctx["verified_map"]
        map_grid   = verified["map"]
        player_pos = verified["playerPos"]
        enemy_positions = verified["enemyPositions"]
        npc_positions   = verified["npcPositions"]
        chest_positions = verified["chestPositions"]

        # Build enemies with verified positions
        char_enemies = ctx["chars"].get("enemies", [])
        enemies = []
        for i, e in enumerate(char_enemies):
            pos = enemy_positions[i] if i < len(enemy_positions) else {"x": 5, "y": 5}
            enemies.append({
                **e, "id": i,
                "x": pos["x"], "y": pos["y"],
                "currentHp": e.get("hp", 40), "alive": True,
            })

        # Build NPCs with verified positions
        char_npcs = ctx["chars"].get("npcs", [])
        npcs = []
        for i, n in enumerate(char_npcs):
            pos = npc_positions[i] if i < len(npc_positions) else {"x": 3, "y": 3}
            npcs.append({
                **n, "id": i,
                "x": pos["x"], "y": pos["y"],
            })

        # Build chests with verified positions
        loot_pool = ctx["items"].get("chestLoot", [])
        default_loot = [
            {"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"},
            {"name": "Mana Potion", "type": "consumable", "mana": 30, "description": "Restores 30 MP"},
            {"name": "Gold Coins", "type": "consumable", "heal": 0, "description": "Shiny coins"},
        ]
        if not loot_pool:
            loot_pool = default_loot
        chests = []
        for i, pos in enumerate(chest_positions):
            chest_loot = loot_pool[i] if i < len(loot_pool) else default_loot[i % len(default_loot)]
            if isinstance(chest_loot, str):
                chest_loot = _normalize_string_item(chest_loot)
            chests.append({
                "x": pos["x"], "y": pos["y"],
                "opened": False, "loot": chest_loot,
            })

        # Resolve stats: custom > preset > default
        CLASS_STATS = {
            "warrior": {"attack": 18, "defense": 12, "hp": 100, "mp": 30},
            "mage":    {"attack": 12, "defense": 6,  "hp": 70,  "mp": 100},
            "rogue":   {"attack": 15, "defense": 9,  "hp": 85,  "mp": 50},
        }
        default_stats = {"attack": 14, "defense": 10, "hp": 100, "mp": 50}
        cs = custom_stats if custom_stats else CLASS_STATS.get(hero_class, default_stats)

        hero_hp = cs.get("hp", 100)
        hero_mp = cs.get("mp", 50)

        # Normalize starting items to structured format
        raw_items = ctx["items"].get("startingItems", [
            {"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"},
            {"name": "Iron Sword", "type": "weapon", "attack": 5, "description": "A sturdy blade"},
        ])
        inventory = []
        for it in raw_items:
            if isinstance(it, str):
                inventory.append(_normalize_string_item(it))
            elif isinstance(it, dict):
                inventory.append(it)

        return {
            "world":     ctx["world"],
            "story":     ctx["story"],
            "intro":     ctx["intro"],
            "map":       map_grid,
            "enemies":   enemies,
            "npcs":      npcs,
            "chests":    chests,
            "playerPos": player_pos,
            # Store original data for chapter regeneration
            "chars":     ctx["chars"],
            "items":     ctx["items"],
            "heroStats": {
                "name":      hero_name,
                "class":     hero_class,
                "hp":        hero_hp, "maxHp": hero_hp,
                "mp":        hero_mp, "maxMp": hero_mp,
                "attack":    cs.get("attack", 14),
                "defense":   cs.get("defense", 10),
                "level":     1, "xp": 0, "xpToNext": 100,
                "gold":      50,
                "inventory": inventory,
                "equipped":  {"weapon": None, "armor": None, "accessory": None},
                "abilities": ctx["items"].get("abilities", []),
                "chapter":   0,
            },
        }

    def _load_game_logic(self, code: str) -> types.ModuleType:
        """Dynamically load the AI-generated Python game logic module."""
        mod = types.ModuleType("_generated_game_logic")
        exec(compile(code, "<generated_game_logic>", "exec"), mod.__dict__)
        return mod

    # ── Helpers ───────────────────────────────────────────

    @staticmethod
    def _make_emitter(queue: asyncio.Queue):
        async def emit(step: str, message: str, level: str = "info", progress: float = 0.0):
            await queue.put(ProgressEvent(step=step, message=message, level=level, progress=progress))
        return emit
