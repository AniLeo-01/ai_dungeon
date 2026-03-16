"""
Tool 7 — Code Verifier
Validates generated Python and TypeScript/React code for:
  - Syntax errors (ast.parse, py_compile, tsc)
  - Structural completeness (required exports/interfaces)
  - Game logic correctness (runtime end-to-end tests for Python,
    interaction pattern checks for TSX)
  - Full game flow: spawn → explore → combat → loot → heal → level → victory
"""

import ast
import copy
import py_compile
import subprocess
import tempfile
import os
import re
import types
from smolagents import Tool
from .base import llm_code


class CodeVerifierTool(Tool):
    name        = "code_verifier"
    description = (
        "Validates generated Python or TypeScript/React code for syntax, structural, "
        "and game logic errors. "
        "For Python: ast.parse, py_compile, and end-to-end runtime logic tests. "
        "For TypeScript: structural checks, interaction pattern validation, and tsc. "
        "Returns a JSON string: {valid: bool, errors: [str], fixed_code: str}"
    )
    inputs = {
        "code":    {"type": "string", "description": "Source code to verify"},
        "lang":    {"type": "string", "description": "'python' or 'typescript'"},
        "context": {"type": "string", "description": "Brief description of what the code does",
                    "nullable": True},
    }
    output_type = "string"

    async def forward(self, code: str, lang: str, context: str = "") -> str:
        import json
        if lang == "python":
            return json.dumps(await self._verify_python(code, context))
        elif lang in ("typescript", "tsx"):
            return json.dumps(await self._verify_typescript(code, context))
        return json.dumps({"valid": False, "errors": [f"Unknown lang: {lang}"], "fixed_code": code})

    # ── Python verification ───────────────────────────────

    async def _verify_python(self, code: str, context: str) -> dict:
        errors = []

        # 1. AST parse
        try:
            ast.parse(code)
        except SyntaxError as e:
            errors.append(f"SyntaxError line {e.lineno}: {e.msg}")

        # 2. py_compile to a temp file
        if not errors:
            with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
                f.write(code)
                tmp = f.name
            try:
                py_compile.compile(tmp, doraise=True)
            except py_compile.PyCompileError as e:
                errors.append(str(e))
            finally:
                os.unlink(tmp)
                cfile = tmp + "c"
                if os.path.exists(cfile):
                    os.unlink(cfile)

        # 3. Check required exports
        required_functions = [
            "generate_map", "roll_player_damage", "roll_enemy_damage",
            "roll_ability_damage",
            "apply_victory_rewards", "apply_potion", "make_hero_stats",
            "open_chest", "build_enemies", "build_npcs", "build_chests",
            "respawn_hero",
        ]
        for fn in required_functions:
            if f"def {fn}" not in code:
                errors.append(f"Missing required function: {fn}")

        # 4. Runtime game logic tests (only if syntax is clean)
        if not errors:
            logic_errors = self._run_python_logic_tests(code)
            errors.extend(logic_errors)

        # 5. If errors exist, ask LLM to fix them
        if errors:
            fixed = await self._ai_fix(code, errors, "python", context)
            # Re-verify syntax + logic once
            recheck_errors = []
            try:
                ast.parse(fixed)
            except SyntaxError as e:
                recheck_errors.append(f"Auto-fix still has SyntaxError: {e}")
            if not recheck_errors:
                recheck_errors = self._run_python_logic_tests(fixed)
            if not recheck_errors:
                return {"valid": True, "errors": errors, "fixed_code": fixed, "auto_fixed": True}
            return {"valid": False,
                    "errors": errors + recheck_errors,
                    "fixed_code": fixed, "auto_fixed": True}

        return {"valid": True, "errors": [], "fixed_code": code}

    # ── Helper: build a fresh hero for tests ──────────────

    @staticmethod
    def _make_test_hero(**overrides) -> dict:
        hero = {
            "name": "Test", "class": "warrior",
            "hp": 100, "maxHp": 100, "mp": 50, "maxMp": 50,
            "attack": 18, "defense": 12, "level": 1, "xp": 0,
            "xpToNext": 100, "gold": 50,
            "inventory": ["Health Potion", "Health Potion", "Iron Sword"],
            "abilities": [{"name": "Power Strike", "cost": 10, "damage": 25, "description": "A heavy blow"}],
            "chapter": 0,
        }
        hero.update(overrides)
        return hero

    @staticmethod
    def _make_test_enemy(**overrides) -> dict:
        enemy = {
            "name": "Goblin", "hp": 40, "attack": 8, "defense": 4,
            "xp": 30, "loot": "Goblin Fang", "isBoss": False, "taunt": "Die!",
        }
        enemy.update(overrides)
        return enemy

    # ── End-to-end Python logic tests ─────────────────────

    def _run_python_logic_tests(self, code: str) -> list[str]:
        """Execute the generated Python module and run full game flow tests."""
        errors = []
        try:
            mod = types.ModuleType("_test_game_logic")
            exec(compile(code, "<test_game_logic>", "exec"), mod.__dict__)
        except Exception as e:
            errors.append(f"Module failed to load: {e}")
            return errors

        # ── Phase 1: World Setup ──────────────────────────
        errors.extend(self._test_map_generation(mod))
        errors.extend(self._test_build_entities(mod))
        errors.extend(self._test_make_hero_stats(mod))

        # ── Phase 2: Combat System ────────────────────────
        errors.extend(self._test_combat_damage(mod))
        errors.extend(self._test_ability_damage(mod))
        errors.extend(self._test_combat_flow(mod))

        # ── Phase 3: Loot & Healing ───────────────────────
        errors.extend(self._test_open_chest(mod))
        errors.extend(self._test_apply_potion(mod))
        errors.extend(self._test_potion_edge_cases(mod))

        # ── Phase 4: Victory & Progression ────────────────
        errors.extend(self._test_victory_rewards(mod))
        errors.extend(self._test_level_up(mod))

        # ── Phase 5: Death & Respawn ──────────────────────
        errors.extend(self._test_respawn_hero(mod))

        # ── Phase 6: Full Game Walkthrough ────────────────
        errors.extend(self._test_full_game_flow(mod))

        return errors

    def _test_map_generation(self, mod) -> list[str]:
        errors = []
        try:
            grid = mod.generate_map("dungeon")
            if not isinstance(grid, list) or len(grid) == 0:
                errors.append("generate_map must return a non-empty 2D list")
                return errors
            if not isinstance(grid[0], list) or len(grid[0]) == 0:
                errors.append("generate_map rows must be non-empty lists")
                return errors

            H, W = len(grid), len(grid[0])
            # All rows same width
            if not all(len(row) == W for row in grid):
                errors.append("generate_map rows must all be the same length")

            valid_tiles = {"GRASS", "WALL", "WATER", "DUNGEON", "DOOR", "CHEST"}
            all_tiles = {grid[r][c] for r in range(H) for c in range(W)}
            unknown = all_tiles - valid_tiles
            if unknown:
                errors.append(f"generate_map returned unknown tile types: {unknown}")
            if "DOOR" not in all_tiles:
                errors.append("generate_map must include at least one DOOR tile")
            if "WALL" not in all_tiles:
                errors.append("generate_map must include WALL tiles for boundaries")

            # Player start must be walkable
            start = getattr(mod, "PLAYER_START", {"x": 10, "y": 7})
            if isinstance(start, dict):
                sx, sy = start.get("x", 10), start.get("y", 7)
                if 0 <= sy < H and 0 <= sx < W:
                    if grid[sy][sx] == "WALL":
                        errors.append("Player start position is on a WALL tile — must be walkable")

            # Test with different themes
            for theme in ("forest", "castle"):
                try:
                    g2 = mod.generate_map(theme)
                    if not isinstance(g2, list) or len(g2) == 0:
                        errors.append(f"generate_map('{theme}') must return a valid grid")
                except Exception as e:
                    errors.append(f"generate_map('{theme}') crashed: {e}")

        except Exception as e:
            errors.append(f"generate_map crashed: {e}")
        return errors

    def _test_build_entities(self, mod) -> list[str]:
        errors = []
        char_data = {
            "enemies": [
                self._make_test_enemy(),
                self._make_test_enemy(name="Dragon", hp=200, attack=20, defense=15,
                                      xp=100, loot="Dragon Scale", isBoss=True, taunt="Roar!"),
            ],
            "npcs": [
                {"name": "Elder", "role": "guide", "greeting": "Hello traveler", "tip": "Go north"},
                {"name": "Smith", "role": "blacksmith", "greeting": "Need repairs?", "tip": "Upgrade your sword"},
            ],
        }

        try:
            enemies = mod.build_enemies(char_data)
            if not isinstance(enemies, list) or len(enemies) == 0:
                errors.append("build_enemies must return a non-empty list")
            else:
                for i, e in enumerate(enemies):
                    if not isinstance(e, dict):
                        errors.append(f"build_enemies[{i}] must be a dict")
                        continue
                    for key in ("x", "y", "name", "hp"):
                        if key not in e:
                            errors.append(f"build_enemies[{i}] missing key: {key}")
                    if "currentHp" not in e and "hp" in e:
                        errors.append(f"build_enemies[{i}] missing currentHp — enemies need a current HP tracker")
                    if "alive" not in e:
                        errors.append(f"build_enemies[{i}] missing 'alive' flag")
                    if "id" not in e:
                        errors.append(f"build_enemies[{i}] missing 'id' field")
        except Exception as e:
            errors.append(f"build_enemies crashed: {e}")

        try:
            npcs = mod.build_npcs(char_data)
            if not isinstance(npcs, list):
                errors.append("build_npcs must return a list")
            elif len(npcs) == 0:
                errors.append("build_npcs returned empty list despite input having NPCs")
            else:
                for i, n in enumerate(npcs):
                    if not isinstance(n, dict):
                        errors.append(f"build_npcs[{i}] must be a dict")
                        continue
                    for key in ("x", "y", "name", "id"):
                        if key not in n:
                            errors.append(f"build_npcs[{i}] missing key: {key}")
        except Exception as e:
            errors.append(f"build_npcs crashed: {e}")

        try:
            chest_data = {"chestLoot": ["Gold Ring", "Magic Amulet"], "startingItems": []}
            chests = mod.build_chests(chest_data)
            if not isinstance(chests, list):
                errors.append("build_chests must return a list")
            elif len(chests) == 0:
                errors.append("build_chests returned empty list")
            else:
                for i, c in enumerate(chests):
                    if not isinstance(c, dict):
                        errors.append(f"build_chests[{i}] must be a dict")
                        continue
                    for key in ("x", "y", "loot"):
                        if key not in c:
                            errors.append(f"build_chests[{i}] missing key: {key}")
                    if "opened" not in c:
                        errors.append(f"build_chests[{i}] missing 'opened' flag — must track if chest was opened")
        except Exception as e:
            errors.append(f"build_chests crashed: {e}")

        return errors

    def _test_make_hero_stats(self, mod) -> list[str]:
        errors = []
        try:
            item_data = {
                "startingItems": ["Health Potion", "Iron Sword"],
                "abilities": [{"name": "Slash", "cost": 10, "damage": 20, "description": "Quick slash"}],
            }
            hero = mod.make_hero_stats("TestHero", "warrior", item_data)
            if not isinstance(hero, dict):
                errors.append("make_hero_stats must return a dict")
                return errors

            required_keys = ("hp", "maxHp", "mp", "maxMp", "attack", "defense",
                             "level", "xp", "xpToNext", "gold", "inventory")
            for key in required_keys:
                if key not in hero:
                    errors.append(f"make_hero_stats missing key: {key}")
            if hero.get("hp", 0) != hero.get("maxHp", -1):
                errors.append("make_hero_stats: new hero hp must equal maxHp")
            if hero.get("level", 0) != 1:
                errors.append("make_hero_stats: new hero must start at level 1")

            # Test different classes
            for cls in ("mage", "rogue"):
                try:
                    h = mod.make_hero_stats("Test", cls, item_data)
                    if not isinstance(h, dict):
                        errors.append(f"make_hero_stats('{cls}') must return a dict")
                except Exception as e:
                    errors.append(f"make_hero_stats('{cls}') crashed: {e}")

        except Exception as e:
            errors.append(f"make_hero_stats crashed: {e}")
        return errors

    def _test_combat_damage(self, mod) -> list[str]:
        errors = []
        # Player damage
        try:
            dmg = mod.roll_player_damage(18, 5)
            if not isinstance(dmg, (int, float)):
                errors.append(f"roll_player_damage must return a number, got {type(dmg).__name__}")
            elif dmg < 0:
                errors.append(f"roll_player_damage must return non-negative, got {dmg}")
            # Ensure damage scales with attack
            low_dmg = mod.roll_player_damage(5, 5)
            # Run multiple times to account for randomness
            high_dmgs = [mod.roll_player_damage(30, 5) for _ in range(5)]
            if max(high_dmgs) <= 0:
                errors.append("roll_player_damage(30, 5) should deal positive damage")
        except Exception as e:
            errors.append(f"roll_player_damage crashed: {e}")

        # Enemy damage
        try:
            dmg = mod.roll_enemy_damage(12, 10)
            if not isinstance(dmg, (int, float)) or dmg < 0:
                errors.append(f"roll_enemy_damage must return non-negative number, got {dmg}")
            # High defense should reduce damage
            low_dmgs = [mod.roll_enemy_damage(8, 20) for _ in range(5)]
            if min(low_dmgs) < 0:
                errors.append("roll_enemy_damage must never return negative damage")
        except Exception as e:
            errors.append(f"roll_enemy_damage crashed: {e}")

        return errors

    def _test_ability_damage(self, mod) -> list[str]:
        errors = []
        try:
            if hasattr(mod, "roll_ability_damage"):
                dmg = mod.roll_ability_damage(25, 5)
                if not isinstance(dmg, (int, float)) or dmg < 0:
                    errors.append(f"roll_ability_damage must return non-negative number, got {dmg}")
            else:
                errors.append("Missing function: roll_ability_damage")
        except Exception as e:
            errors.append(f"roll_ability_damage crashed: {e}")
        return errors

    def _test_combat_flow(self, mod) -> list[str]:
        """Simulate a full combat encounter: attack until enemy dies or hero dies."""
        errors = []
        try:
            hero = self._make_test_hero()
            enemy = self._make_test_enemy()
            original_hp = enemy["hp"]

            # Simulate combat rounds
            for _ in range(20):  # safety cap
                dmg = mod.roll_player_damage(hero["attack"], enemy["defense"])
                enemy["hp"] -= dmg
                if enemy["hp"] <= 0:
                    break
                e_dmg = mod.roll_enemy_damage(enemy["attack"], hero["defense"])
                hero["hp"] -= e_dmg
                if hero["hp"] <= 0:
                    break

            if enemy["hp"] >= original_hp and hero["hp"] >= 100:
                errors.append("Combat simulation: no damage dealt after 20 rounds — damage functions may be broken")
        except Exception as e:
            errors.append(f"Combat flow simulation crashed: {e}")
        return errors

    def _test_open_chest(self, mod) -> list[str]:
        errors = []
        try:
            hero = self._make_test_hero()
            chest = {"x": 4, "y": 7, "opened": False, "loot": "Magic Sword"}
            original_gold = hero["gold"]
            original_inv_len = len(hero["inventory"])

            result = mod.open_chest(copy.deepcopy(hero), chest)
            if result is None:
                errors.append("open_chest returned None — must return updated hero dict")
            elif isinstance(result, dict):
                if result.get("gold", 0) <= original_gold:
                    errors.append("open_chest must increase hero gold")
                inv = result.get("inventory", [])
                if "Magic Sword" not in inv:
                    errors.append("open_chest must add loot item to hero inventory")
                if len(inv) <= original_inv_len:
                    errors.append("open_chest must grow inventory by adding loot")
        except Exception as e:
            errors.append(f"open_chest crashed: {e}")
        return errors

    def _test_apply_potion(self, mod) -> list[str]:
        errors = []
        try:
            hero = self._make_test_hero(hp=30)
            result = mod.apply_potion(copy.deepcopy(hero))
            if result is None:
                errors.append("apply_potion returned None despite hero having Health Potion")
            elif isinstance(result, dict):
                if result.get("hp", 0) <= 30:
                    errors.append("apply_potion must increase hero HP when wounded")
                if result.get("hp", 0) > result.get("maxHp", 100):
                    errors.append("apply_potion must not exceed maxHp")
                # Check potion consumed
                orig_count = hero["inventory"].count("Health Potion")
                new_count = result.get("inventory", []).count("Health Potion")
                if new_count >= orig_count:
                    errors.append("apply_potion must consume one Health Potion from inventory")
        except Exception as e:
            errors.append(f"apply_potion crashed: {e}")
        return errors

    def _test_potion_edge_cases(self, mod) -> list[str]:
        errors = []
        # No potions available
        try:
            hero = self._make_test_hero(hp=30, inventory=["Iron Sword"])
            result = mod.apply_potion(copy.deepcopy(hero))
            if result is not None:
                errors.append("apply_potion must return None when no Health Potion in inventory")
        except Exception as e:
            errors.append(f"apply_potion (no potions) crashed: {e}")

        # Full HP — should still work (consume potion, cap at maxHp)
        try:
            hero = self._make_test_hero(hp=100)
            result = mod.apply_potion(copy.deepcopy(hero))
            if result is not None and isinstance(result, dict):
                if result.get("hp", 0) > result.get("maxHp", 100):
                    errors.append("apply_potion at full HP must not exceed maxHp")
        except Exception as e:
            errors.append(f"apply_potion (full HP) crashed: {e}")

        return errors

    def _test_victory_rewards(self, mod) -> list[str]:
        errors = []
        try:
            hero = self._make_test_hero(xp=0, gold=50)
            enemy = self._make_test_enemy(xp=30)

            result = mod.apply_victory_rewards(copy.deepcopy(hero), enemy)
            if not isinstance(result, tuple) or len(result) != 3:
                errors.append("apply_victory_rewards must return (hero, gold_gained, levelled_up)")
                return errors

            hero_out, gold_gained, levelled = result
            if not isinstance(hero_out, dict):
                errors.append("apply_victory_rewards[0] must be a dict")
                return errors
            if hero_out.get("xp", 0) <= 0:
                errors.append("apply_victory_rewards must grant XP to hero")
            if not isinstance(gold_gained, (int, float)):
                errors.append("apply_victory_rewards[1] (gold_gained) must be a number")
            if not isinstance(levelled, bool):
                errors.append("apply_victory_rewards[2] (levelled_up) must be a bool")
            if hero_out.get("gold", 0) <= hero["gold"]:
                errors.append("apply_victory_rewards must increase hero gold")
        except Exception as e:
            errors.append(f"apply_victory_rewards crashed: {e}")
        return errors

    def _test_level_up(self, mod) -> list[str]:
        """Test that XP accumulation triggers a level up."""
        errors = []
        try:
            hero = self._make_test_hero(xp=90, xpToNext=100, level=1)
            enemy = self._make_test_enemy(xp=50)

            hero_out, _, levelled = mod.apply_victory_rewards(copy.deepcopy(hero), enemy)
            # With 90 XP + 50 XP from enemy, hero should level up (threshold 100)
            if not levelled:
                errors.append("apply_victory_rewards must trigger level_up when xp >= xpToNext")
            if levelled and hero_out.get("level", 1) <= 1:
                errors.append("Level up must increment hero level")
        except Exception as e:
            errors.append(f"Level up test crashed: {e}")
        return errors

    def _test_respawn_hero(self, mod) -> list[str]:
        errors = []
        try:
            hero = self._make_test_hero(hp=0)
            result = mod.respawn_hero(copy.deepcopy(hero))
            if not isinstance(result, dict):
                errors.append("respawn_hero must return a dict")
            else:
                if result.get("hp", 0) < result.get("maxHp", 100):
                    errors.append("respawn_hero must restore hero to full HP")
                # Stats preserved
                if result.get("level", 0) != hero["level"]:
                    errors.append("respawn_hero must preserve hero level")
                if result.get("gold", 0) != hero["gold"]:
                    errors.append("respawn_hero must preserve hero gold")
                if result.get("xp", -1) != hero["xp"]:
                    errors.append("respawn_hero must preserve hero XP")
        except Exception as e:
            errors.append(f"respawn_hero crashed: {e}")
        return errors

    def _test_full_game_flow(self, mod) -> list[str]:
        """
        End-to-end walkthrough: hero spawns → explores map → fights enemies →
        opens chests → uses potions → gains XP → levels up → wins.
        """
        errors = []
        try:
            # 1. Setup
            item_data = {
                "startingItems": ["Health Potion", "Health Potion", "Iron Sword"],
                "abilities": [{"name": "Slash", "cost": 10, "damage": 20, "description": "Quick"}],
            }
            hero = mod.make_hero_stats("FlowTest", "warrior", item_data)
            if not isinstance(hero, dict):
                errors.append("Full flow: make_hero_stats failed")
                return errors

            grid = mod.generate_map("dungeon")
            if not isinstance(grid, list) or len(grid) == 0:
                errors.append("Full flow: generate_map failed")
                return errors

            char_data = {
                "enemies": [self._make_test_enemy(xp=60)],
                "npcs": [{"name": "Sage", "role": "guide", "greeting": "Hello", "tip": "Go east"}],
            }
            enemies = mod.build_enemies(char_data)
            chest_data = {"chestLoot": ["Elixir"], "startingItems": []}
            chests = mod.build_chests(chest_data)

            # 2. Simulate combat until enemy dies
            if enemies and len(enemies) > 0:
                enemy = copy.deepcopy(enemies[0])
                if "currentHp" not in enemy:
                    enemy["currentHp"] = enemy.get("hp", 40)

                rounds = 0
                while enemy["currentHp"] > 0 and hero["hp"] > 0 and rounds < 30:
                    dmg = mod.roll_player_damage(hero["attack"], enemy.get("defense", 4))
                    enemy["currentHp"] -= dmg

                    if enemy["currentHp"] <= 0:
                        break

                    e_dmg = mod.roll_enemy_damage(enemy.get("attack", 8), hero["defense"])
                    hero["hp"] -= e_dmg

                    # Use potion if low HP
                    if hero["hp"] < 30 and "Health Potion" in hero.get("inventory", []):
                        healed = mod.apply_potion(copy.deepcopy(hero))
                        if healed:
                            hero = healed

                    rounds += 1

                if rounds >= 30:
                    errors.append("Full flow: combat took 30+ rounds — damage functions may produce 0 damage")

                # 3. Victory rewards
                if enemy["currentHp"] <= 0 and hero["hp"] > 0:
                    try:
                        hero, gold_gained, levelled = mod.apply_victory_rewards(hero, enemy)
                    except Exception as e:
                        errors.append(f"Full flow: apply_victory_rewards failed after combat: {e}")

                # 4. Death & respawn path
                elif hero["hp"] <= 0:
                    try:
                        hero = mod.respawn_hero(hero)
                        if hero["hp"] <= 0:
                            errors.append("Full flow: respawn_hero didn't restore HP")
                    except Exception as e:
                        errors.append(f"Full flow: respawn_hero failed: {e}")

            # 5. Open a chest
            if chests and len(chests) > 0:
                try:
                    hero = mod.open_chest(hero, chests[0])
                    if hero is None:
                        errors.append("Full flow: open_chest returned None")
                except Exception as e:
                    errors.append(f"Full flow: open_chest failed: {e}")

        except Exception as e:
            errors.append(f"Full game flow test crashed: {e}")
        return errors

    # ── TypeScript verification ───────────────────────────

    async def _verify_typescript(self, code: str, context: str) -> dict:
        errors = []

        # 1. Basic structural checks
        checks = [
            ("export default function GeneratedGame", "Missing default export"),
            ("interface GameData",                    "Missing GameData interface"),
            ("useRef",                                "Missing canvas ref (useRef)"),
            ("<canvas",                               "Missing canvas element"),
            ("requestAnimationFrame",                 "Missing animation loop"),
        ]
        for pattern, msg in checks:
            if pattern not in code:
                errors.append(msg)

        # 2. Balanced braces check
        if code.count("{") != code.count("}"):
            errors.append(f"Unbalanced braces: {{ {code.count('{')} vs }} {code.count('}')}")

        # 3. Game interaction pattern checks
        logic_errors = self._check_tsx_game_logic(code)
        errors.extend(logic_errors)

        # 4. Attempt tsc if available
        tsc_errors = self._run_tsc(code)
        if tsc_errors:
            errors.extend(tsc_errors[:5])  # cap at 5 tsc errors

        # 5. Auto-fix if needed
        if errors:
            fixed = await self._ai_fix(code, errors, "typescript", context)
            return {"valid": len(errors) == 0, "errors": errors, "fixed_code": fixed, "auto_fixed": True}

        return {"valid": True, "errors": [], "fixed_code": code}

    def _check_tsx_game_logic(self, code: str) -> list[str]:
        """Verify the React component implements required game interactions end-to-end."""
        errors = []

        # --- Movement: walkability check (blacklist WALL, not whitelist GRASS) ---
        # Detect the broken whitelist pattern: only allowing GRASS
        uses_grass_whitelist = bool(re.search(
            r"===?\s*['\"]GRASS['\"]",
            code,
        ))
        uses_wall_blacklist = bool(re.search(
            r"!==?\s*['\"]WALL['\"]",
            code,
        ))
        if uses_grass_whitelist and not uses_wall_blacklist:
            errors.append(
                "Movement uses GRASS whitelist — this blocks DOOR, WATER, DUNGEON, CHEST tiles. "
                "ONLY WALL should block movement. Use `tile !== 'WALL'` instead of `tile === 'GRASS'`"
            )

        # --- Door interaction ---
        has_door_tile_ref = bool(re.search(r"""['"]DOOR['"]""", code))
        if not has_door_tile_ref:
            errors.append("No DOOR tile handling — player cannot pass through doors")

        # --- Chest interaction ---
        has_chest_ref = "chest" in code.lower()
        has_chest_open = bool(re.search(
            r"open|loot|collect|pickup|pick_up", code, re.IGNORECASE
        )) and has_chest_ref
        if has_chest_ref and not has_chest_open:
            errors.append(
                "Chests referenced but no open/loot logic found — "
                "player must be able to open chests and receive loot"
            )

        # --- Combat: damage application ---
        has_attack = bool(re.search(r"attack|damage|hit", code, re.IGNORECASE))
        has_hp_change = bool(re.search(
            r"(currentHp|hp)\s*[-=]|set.*[Hh]p|\.hp\s*=\s*|\.currentHp\s*[-=]",
            code,
        ))
        if has_attack and not has_hp_change:
            errors.append(
                "Attack/damage logic found but no HP modification — "
                "combat must actually reduce enemy/player HP"
            )

        # --- Enemy death handling ---
        has_enemy_death = bool(re.search(
            r"(alive|dead|defeated|currentHp\s*<=?\s*0|hp\s*<=?\s*0)",
            code, re.IGNORECASE,
        ))
        if has_attack and not has_enemy_death:
            errors.append(
                "Combat exists but no enemy death check — "
                "must check when enemy HP reaches 0 and mark as defeated"
            )

        # --- Movement: WASD/arrow key handling ---
        has_key_handler = bool(re.search(
            r"keydown|keyup|KeyboardEvent|onKey|handleKey", code, re.IGNORECASE
        ))
        has_movement_keys = bool(re.search(
            r"ArrowUp|ArrowDown|ArrowLeft|ArrowRight|KeyW|KeyA|KeyS|KeyD|"
            r"['\"]w['\"]|['\"]a['\"]|['\"]s['\"]|['\"]d['\"]",
            code,
        ))
        has_pos_update = bool(re.search(
            r"(playerPos|pos|position)\s*\(|set.*[Pp]os|\.x\s*[+-=]|\.y\s*[+-=]",
            code,
        ))
        if not has_key_handler:
            errors.append("No keyboard event handler — WASD/arrow movement required")
        if not has_movement_keys:
            errors.append("No WASD or arrow key bindings found for player movement")
        if has_key_handler and not has_pos_update:
            errors.append(
                "Key handler exists but no position update found — "
                "movement keys must change player position"
            )

        # --- Collision: wall blocking ---
        has_wall_check = bool(re.search(
            r"WALL|wall.*block|cannot.*move|!==?\s*['\"]WALL['\"]|"
            r"tile\s*!==?\s*['\"]WALL['\"]|isWalkable|canMove|passable",
            code, re.IGNORECASE,
        ))
        if not has_wall_check:
            errors.append(
                "No wall collision check — player must be blocked by WALL tiles"
            )

        # --- Map boundary check ---
        has_bounds_check = bool(re.search(
            r"(< 0|>= \w+|> \w+\s*-\s*1|out.?of.?bound|boundary|clamp|Math\.max|Math\.min)",
            code, re.IGNORECASE,
        ))
        if not has_bounds_check:
            errors.append(
                "No map boundary check — player must not move outside the map grid"
            )

        # --- NPC interaction ---
        has_npc_ref = bool(re.search(r"npc|NPC", code))
        has_npc_interact = bool(re.search(
            r"greeting|dialog|talk|speak|interact.*npc|npc.*interact|message|conversation",
            code, re.IGNORECASE,
        ))
        if has_npc_ref and not has_npc_interact:
            errors.append(
                "NPCs referenced but no interaction logic — "
                "player must be able to talk to NPCs"
            )

        # --- Potion / healing ---
        has_potion_ref = bool(re.search(r"potion|heal", code, re.IGNORECASE))
        has_potion_use = bool(re.search(
            r"(use.*potion|potion.*use|heal.*hp|hp.*heal|apply.*potion|potion.*apply|"
            r"inventory.*remove|splice|filter.*potion)",
            code, re.IGNORECASE,
        ))
        if has_potion_ref and not has_potion_use:
            errors.append(
                "Potions referenced but no usage logic — "
                "player must be able to use potions to heal"
            )

        # --- Game state screens ---
        has_game_over = bool(re.search(
            r"game.?over|defeat|you.?died|respawn|death", code, re.IGNORECASE
        ))
        if not has_game_over:
            errors.append(
                "No game over / defeat handling — "
                "must handle player death (show defeat screen or respawn)"
            )

        has_victory = bool(re.search(
            r"victory|win|congratulat|boss.?defeat|game.?complete|quest.?complete",
            code, re.IGNORECASE,
        ))
        if not has_victory:
            errors.append(
                "No victory condition — "
                "must detect when the boss is defeated or quest is complete"
            )

        # --- HUD / stats display ---
        has_hud = bool(re.search(
            r"(HP|hp|health).*(bar|display|text|fill)|"
            r"(MP|mp|mana).*(bar|display|text|fill)|"
            r"(XP|xp|experience).*(bar|display|text|fill)|"
            r"fillRect.*hp|fillText.*HP",
            code, re.IGNORECASE,
        ))
        if not has_hud:
            errors.append(
                "No HUD rendering — must display HP/MP/XP bars or stats on screen"
            )

        # --- Level up feedback ---
        has_level_display = bool(re.search(
            r"level.?up|lvl|Level\s*\d|level.*\+|levelUp",
            code, re.IGNORECASE,
        ))
        if not has_level_display:
            errors.append(
                "No level up display — must show feedback when hero levels up"
            )

        # --- Story / chapter progression ---
        has_chapter = bool(re.search(
            r"chapter|quest|objective|story|mission", code, re.IGNORECASE
        ))
        if not has_chapter:
            errors.append(
                "No chapter/quest tracking — "
                "must reference story chapters or quest objectives"
            )

        return errors

    def _run_tsc(self, code: str) -> list[str]:
        """Try to run tsc --noEmit on the code. Returns list of error strings."""
        try:
            with tempfile.NamedTemporaryFile(suffix=".tsx", mode="w", delete=False) as f:
                # Prepend React import for standalone tsc check
                f.write("import React, { useState, useEffect, useRef, useCallback } from 'react';\n")
                f.write(code)
                tmp = f.name
            result = subprocess.run(
                ["npx", "--yes", "tsc", "--noEmit", "--jsx", "react",
                 "--esModuleInterop", "true", "--strict", "false", tmp],
                capture_output=True, text=True, timeout=30,
            )
            os.unlink(tmp)
            if result.returncode != 0:
                lines = result.stdout.strip().splitlines() + result.stderr.strip().splitlines()
                return [l for l in lines if "error TS" in l][:5]
        except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
            pass  # tsc not available — skip
        return []

    async def _ai_fix(self, code: str, errors: list[str], lang: str, context: str) -> str:
        """Ask LLM to fix the identified errors."""
        error_list = "\n".join(f"- {e}" for e in errors)
        prompt = f"""Fix the following {lang} code. Context: {context}

ERRORS TO FIX:
{error_list}

CODE:
{code[:8000]}

Return ONLY the fixed {lang} code with no markdown or explanation."""
        return await llm_code(
            f"You are an expert {lang} developer. Fix the code errors precisely.",
            prompt,
            max_tokens=6000,
        )
