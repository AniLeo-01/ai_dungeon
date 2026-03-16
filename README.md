# DungeonForge — AI-Powered 8-Bit RPG Game Builder

> Build complete, playable 8-bit RPG games from a text prompt. An AI orchestrator runs 9 specialized agents — world builder, story writer, character designer, item forge, scene director, game logic generator, React UI generator, code verifier, and map builder — producing a turn-based dungeon crawler with procedurally generated maps, AI-driven NPCs, chapter progression, and a full combat system.

> Built with **smolagents** (HuggingFace), **FastAPI**, **PostgreSQL**, **React/TypeScript**, and **Anthropic Claude**.

---

## Table of Contents

- [Motivation](#motivation)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [The Agent Pipeline](#the-agent-pipeline)
- [Game Engine](#game-engine)
- [Map Generation & Verification](#map-generation--verification)
- [Combat System](#combat-system)
- [Chapter Progression](#chapter-progression)
- [Equipment & Inventory](#equipment--inventory)
- [NPC Dialogue](#npc-dialogue)
- [Database Schema](#database-schema)
- [API Reference](#api-reference)
- [Frontend Architecture](#frontend-architecture)
- [LLM Provider Configuration](#llm-provider-configuration)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Tech Stack](#tech-stack)

---

## Motivation

Most AI game generators produce static text or images. DungeonForge generates a **fully playable game engine** — complete Python game logic, verified TypeScript/React UI, procedural maps, balanced combat, and a multi-chapter storyline — all from a single prompt. The goal is to demonstrate that a multi-agent AI pipeline can produce working, interactive software, not just prose.

Every game is unique. The AI generates thematic world lore, enemy rosters, item sets, storylines, and opening narratives that are internally consistent with the player's chosen RPG type and storyboard. The generated code is verified, auto-fixed, and stress-tested before the player ever sees it.

---

## How It Works

```
User fills out the builder form (RPG type, storyboard, hero name/class)
              │
              ▼
   POST /api/build → GameSession created in PostgreSQL
              │
              ▼
   Background task spawns GameOrchestrator
              │
              ▼
   9 AI agents run in pipeline (some concurrent)
   Progress streamed to browser via Server-Sent Events
              │
              ▼
   Game state, code assets, and map stored in PostgreSQL
              │
              ▼
   Frontend loads GameScreen — player explores, fights, loots, and advances chapters
```

The entire build takes 30-90 seconds depending on LLM response times. The player watches real-time progress as each agent completes its work.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│  Browser (React 18 + TypeScript 5 + HTML5 Canvas)                │
│                                                                   │
│  BuilderScreen ──▶ GeneratingScreen (SSE) ──▶ GameScreen         │
│  - RPG type          - Real-time agent logs      - Canvas map    │
│  - Storyboard        - Progress bar (0-100%)     - Combat UI     │
│  - Hero creation     - Agent legend              - HUD overlay   │
│    (preset/custom/AI)                            - Chapter flow   │
└────────────────────────────────┬─────────────────────────────────┘
                                 │ HTTP + SSE
┌────────────────────────────────▼─────────────────────────────────┐
│  FastAPI Backend (async)                                          │
│                                                                   │
│  routers/build.py  — Build pipeline + SSE stream                  │
│  routers/game.py   — Game state CRUD + combat + chapter advance   │
│  routers/hero.py   — AI hero class generation                     │
│                                                                   │
│  agents/orchestrator.py — GameOrchestrator (9-step pipeline)      │
│  agents/tools/*.py      — 8 smolagents Tool subclasses            │
│  agents/fallback_mapgen.py — Deterministic fallback game logic    │
└────────────────────────────────┬─────────────────────────────────┘
                                 │ asyncpg (async PostgreSQL)
┌────────────────────────────────▼─────────────────────────────────┐
│  PostgreSQL 16                                                    │
│                                                                   │
│  game_sessions     — Build config + compiled game data (JSONB)    │
│  build_logs        — Streaming progress entries                   │
│  generated_assets  — Python + TSX + world JSON code artifacts     │
│  live_game_states  — Mutable runtime state (hero, map, enemies)   │
└──────────────────────────────────────────────────────────────────┘
```

---

## The Agent Pipeline

The `GameOrchestrator` coordinates 9 steps. Steps 2-4 run **concurrently** via `asyncio.gather()`. Steps 6-7 include verify-regenerate loops (up to 3 attempts each).

| Step | Agent / Tool | What It Does | Output |
|------|-------------|--------------|--------|
| 1 | **WorldBuilderTool** | Generates world name, lore, main quest, locations, villain faction, map theme | JSON: `{worldName, lore, mainQuest, locations, faction, theme}` |
| 2 | **StoryWriterTool** | Writes a 3-chapter narrative with objectives, hints, intro, and victory message | JSON: `{intro, chapters: [{title, objective, hint}], victory}` |
| 3 | **CharacterDesignerTool** | Creates enemy roster (with stats, sprites, taunts) and NPC cast (with roles, tips) | JSON: `{enemies: [...], npcs: [...]}` |
| 4 | **ItemForgeTool** | Forges starting gear, abilities (with MP cost/damage), and chest loot | JSON: `{startingItems, abilities, chestLoot}` |
| 5 | **Scene Director** (direct LLM) | Composes a dramatic 2-3 sentence opening narrative | Plain text |
| 6 | **GameLogicGeneratorTool** + **CodeVerifierTool** | Generates a complete Python game engine module, then verifies it (AST parse, py_compile, 6-phase runtime tests). Auto-fixes errors via LLM if needed. Up to 3 attempts. | Python source code |
| 7 | **ReactUIGeneratorTool** + **CodeVerifierTool** | Generates a full TypeScript/React canvas game component, then verifies it (structural checks, interaction pattern validation, optional tsc). Auto-fixes errors via LLM if needed. Up to 3 attempts. | TypeScript/TSX source code |
| 8 | **MapBuilderTool** | Procedurally generates a 20x15 tile map with flood-fill connectivity verification and auto-repair | JSON: `{map, playerPos, enemyPositions, npcPositions, chestPositions}` |
| 9 | **State Assembler** | Combines all outputs into the final game state: places entities at verified positions, resolves hero stats, normalizes items | Complete game data dict |

### Tool Details

#### WorldBuilderTool (Step 1)
- **LLM prompt**: "You are a game world-builder agent. Create vivid, internally consistent RPG universes."
- **Inputs**: RPG type (e.g., "Sci-Fi RPG"), storyboard (player's story premise)
- **Safe defaults**: Falls back to "Eldoria" with shadow-themed lore if LLM fails
- **Theme**: Must be exactly "dungeon" or "forest" (controls map generation style)

#### StoryWriterTool (Step 2)
- **LLM prompt**: "You are a narrative designer writing cinematic RPG story chapters."
- **Inputs**: World JSON, hero name, hero class
- **Output**: 3 chapters with title/objective/hint, an intro, and a victory message
- **Chapter structure drives the entire game**: boss kills advance chapters, final boss triggers victory

#### CharacterDesignerTool (Step 3)
- **Archetype-based design**: The tool describes *what kinds* of characters to build (2 minions, 2 elites, 1 boss, 3 NPC archetypes) and lets the AI invent everything — names, stats, sprites, dialogue, and loot — to fit the world.
- **Enemy roles**: `minion` (weak foot-soldiers), `elite` (mid-tier threats), `boss` (final challenge with `isBoss: true`).
- **NPC archetypes**: `guide` (quest directions), `trader` (gear talk), `lore-keeper` (backstory/history).
- **Sprite validation**: Sprites must be one of `{goblin, dragon, skeleton, boss}`. Invalid sprites default to `goblin` (or `boss` for boss enemies).
- **Stat validation**: All stat values must exist and be positive integers; missing/invalid values get sensible defaults.
- **Fallback**: If the AI returns fewer than 3 enemies or 2 NPCs, defaults are generated using the world's faction name.
- **Output format**: Enemies have `{name, sprite, hp, attack, defense, xp, loot, taunt, isBoss}`. NPCs have `{name, role, greeting, tip}`.

#### ItemForgeTool (Step 4)
- **LLM prompt**: "You are an RPG item and ability designer creating balanced, thematic gear."
- **Item type system**: `weapon` (attack bonus), `armor` (defense bonus), `consumable` (heal/mana), `accessory` (misc stats)
- **Stat ranges**: Weapons ATK 3-12, Armor DEF 2-8, Consumables heal 25-60 / mana 20-50
- **Guarantees**: At least 1 consumable in starting items, at least 2 consumables in chest loot
- **String normalization**: If the LLM returns plain string items instead of structured dicts, `_guess_item_type()` classifies them by keyword matching (e.g., "sword" → weapon, "potion" → consumable)

#### GameLogicGeneratorTool (Step 6)
- Generates a complete Python module with these required exports:
  - `generate_map(theme)` — procedural 20x15 map
  - `roll_player_damage(attack, defense)`, `roll_ability_damage(damage, defense)`, `roll_enemy_damage(attack, defense)` — combat math
  - `apply_victory_rewards(hero, enemy)` → `(hero, gold_gained, levelled_up)`
  - `apply_potion(hero)` → updated hero or `None`
  - `respawn_hero(hero)` → full HP restore
  - `open_chest(hero, chest)` → loot + 25 gold
  - `build_enemies(char_data)`, `build_npcs(char_data)`, `build_chests(item_data)` — entity builders
  - `make_hero_stats(name, class, item_data)` — fresh hero
- If previous attempt failed verification, errors are fed back for regeneration

#### CodeVerifierTool (Steps 6b, 7b)

**Python verification (6 phases):**
1. **World Setup**: Map generation (valid tiles, dimensions, doors, player start walkable), entity building (positions, IDs, `alive`/`currentHp` flags)
2. **Combat System**: Damage rolls (positive, scales with attack), ability damage
3. **Combat Flow Simulation**: 20-round simulated fight checking that damage actually happens
4. **Loot & Healing**: Chest opening (gold increase, inventory growth), potion usage (HP increase, caps at maxHp, consumes potion, handles no-potion edge case)
5. **Victory & Progression**: XP/gold rewards, level-up trigger at xp >= xpToNext
6. **Full Game Walkthrough**: End-to-end simulation: spawn → fight → heal → loot → victory/death → respawn

**TypeScript verification:**
- Structural: default export, GameData interface, canvas ref, animation loop
- Balanced braces check
- Interaction patterns: WALL blacklist movement (not GRASS whitelist), DOOR handling, chest opening, combat HP modification, enemy death, WASD/arrow keys, wall collision, boundary check, NPC interaction, potion usage, game over/victory screens, HUD rendering, level-up display, chapter tracking
- Optional `tsc --noEmit` if available

**Auto-fix**: On failure, sends errors + code to LLM with "fix these errors" prompt. Re-verifies once. Returns `{valid, errors, fixed_code, auto_fixed}`.

#### MapBuilderTool (Step 8)
See [Map Generation & Verification](#map-generation--verification) below.

---

## Game Engine

The game engine has two layers:

1. **Backend game logic** (`agents/fallback_mapgen.py`): Deterministic Python functions for combat math, item management, and map generation. Used by the FastAPI endpoints for all gameplay.
2. **Frontend renderer** (`GameScreen.tsx`): React component with HTML5 Canvas that renders the 8-bit world, handles input, manages overlays (combat, dialogue, chapter, victory).

All mutable game state lives in PostgreSQL (`live_game_states` table) as JSONB. The frontend is stateless — every action calls the API, which updates the DB and returns the new state.

### Tile System

| Tile | Glyph | Background | Walkable | Notes |
|------|-------|-----------|----------|-------|
| GRASS | `·` | `#14532d` | Yes | Default ground tile |
| WALL | `█` | `#44403c` | **No** | Only blocking tile |
| WATER | `≈` | `#1e3a5f` | Yes | Flavor text: "The water slows your steps..." |
| DUNGEON | `▓` | `#1c1917` | Yes | Room interior fill |
| DOOR | `◻` | `#92400e` | Yes | Flavor text: "You pass through the door..." |
| CHEST | `◈` | `#1c1917` | Yes | Triggers loot pickup on entry |

### Sprite System

All sprites are 8x8 pixel-art patterns rendered as colored rectangles on canvas:

- **Hero**: 3 patterns (warrior, mage, rogue) in class colors (`#4ade80`, `#a855f7`, `#fbbf24`)
- **Enemies**: 4 patterns (goblin, dragon, skeleton, boss) in red (`#ef4444`)
- **NPCs**: 1 pattern in blue (`#60a5fa`)

Sprites animate with a sine-wave "bob" effect. Bosses don't bob (they're too menacing).

### Fog of War

The map uses a three-state visibility system based on the player's position:

| State | Condition | Rendering | Entities Shown |
|-------|-----------|-----------|----------------|
| **Visible** | Within `VISION_RADIUS` (5 tiles, circular) of the player | Fully lit | Yes — enemies, NPCs, chests |
| **Revealed** | Previously explored but now out of range | Dimmed (60% black overlay) | No — terrain only |
| **Unexplored** | Never visited | Pitch black | No |

- Visibility uses Euclidean distance: `dx² + dy² ≤ radius²`
- The revealed set persists across moves using a `Set<string>` ref
- On chapter advance, the revealed set resets (new map = fresh exploration)
- Enemies and NPCs only render when inside the player's active vision radius

---

## Map Generation & Verification

Maps are 20x15 tile grids generated procedurally with **guaranteed connectivity**.

### Generation Algorithm (`MapBuilderTool`)

1. **Fill**: Start with all GRASS
2. **Borders**: WALL on all 4 edges
3. **Rooms**: Place 3-5 non-overlapping rectangles (4-7 wide, 4-6 tall) with WALL edges and themed fill (DUNGEON for dungeon/castle/cave, GRASS for forest/swamp)
4. **Doors**: Punch 2-3 door openings per room on random sides. Clear the tile outside each door to prevent wall-trapping.
5. **Water**: Scatter 3-8 decorative WATER tiles (6-12 for forest/swamp themes)
6. **Player start**: Ensure tile at (10, 7) is walkable

### Connectivity Verification

After generation, the map is verified via **BFS flood-fill**:

1. `_flood_fill(grid, PLAYER_START)` — BFS from player start, returns all reachable walkable tiles
2. `_find_all_regions(grid)` — finds all disconnected walkable regions
3. If multiple regions exist, `_ensure_connectivity()` repairs by:
   - Identifying the region containing the player start
   - For each disconnected region, finding the closest pair of tiles (Manhattan distance, sampled)
   - Carving an **L-shaped corridor** (horizontal then vertical) between them, replacing WALLs with DOORs
   - Re-flooding after each repair to update the main region

The map is regenerated up to 5 times if the reachable tile count is below 30.

### Entity Placement

All entity positions (enemies, NPCs, chests) are chosen **only from verified reachable tiles** using `_pick_positions()`. This guarantees the player can always reach every entity on the map.

---

## Combat System

Turn-based combat triggers when the player walks into an enemy.

### Damage Formulas

```
Player damage = max(1, hero_attack - enemy_defense + random(0, 7))
Ability damage = max(1, ability_damage - enemy_defense + random(0, 5))
Enemy damage   = max(1, enemy_attack - hero_defense + random(0, 5))
```

All damage is floored at 1 — you always deal at least 1 damage.

### Combat Flow

1. **Player turn**: Attack (basic or ability). Ability costs MP.
2. **Enemy defeated** (`currentHp <= 0`):
   - Mark enemy as `alive: false`
   - `apply_victory_rewards`: Grant XP + gold, add loot to inventory
   - Level-up check: if `xp >= xpToNext`, increment level, `ATK+2 DEF+1 maxHP+10`, heal 10 HP
   - **Boss kill**: Check chapter progression (see below)
3. **Enemy survives**: Enemy retaliates with damage
4. **Player defeated** (`hp <= 0`): Respawn at (10, 7) with full HP, keep all stats/items/gold
5. **Potion**: Consumes a consumable with `heal > 0` from inventory, restores HP (capped at maxHp). Enemy still retaliates after potion use.

### Victory Rewards

```python
xp_gain  = enemy.xp
gold_gain = enemy.xp // 2
```

If the enemy has loot (string or dict), it's added to inventory. String loot is normalized to a structured item via `_normalize_string_item()`.

### Level-Up

When `hero.xp >= hero.xpToNext`:
- `level += 1`
- `xp -= xpToNext`
- `xpToNext += 50`
- `attack += 2`, `defense += 1`, `maxHp += 10`
- `hp = min(hp + 10, maxHp)`

---

## Chapter Progression

The story has 3 chapters. Each chapter ends when its **boss is killed**.

### Flow

1. Player kills a boss → backend checks `hero.chapter` vs `len(chapters)`
2. If more chapters remain → outcome = `chapter_complete`
   - Frontend shows "Chapter Complete" overlay with next chapter title
   - Player clicks "Continue Quest" → calls `POST /api/game/{id}/advance-chapter`
3. If last chapter → outcome = `game_complete`
   - Frontend shows "Victory" overlay with the story's victory message
   - Player can click "Play Again" (page reload)

### Chapter Advance (`/advance-chapter`)

When advancing to the next chapter:

1. Increment `hero.chapter`, restore HP/MP to max
2. Generate a **new verified map** via `MapBuilderTool`
3. **Scale enemies** by `1.0 + chapter * 0.4` (40% harder per chapter):
   - HP, attack, defense, and XP all scale
4. Place enemies, NPCs, and chests at new verified positions
5. Persist everything to `LiveGameState`
6. Return full new state to frontend
7. Frontend shows a scene overlay with the new chapter's title and objective

---

## Equipment & Inventory

### Item Types

| Type | Slot | Stats | Use Action |
|------|------|-------|-----------|
| `weapon` | weapon | `attack` bonus | Equip (replaces current weapon) |
| `armor` | armor | `defense` bonus | Equip (replaces current armor) |
| `accessory` | accessory | `attack` + `defense` | Equip (replaces current accessory) |
| `consumable` | — | `heal` and/or `mana` | Consume (restores HP/MP, removed from inventory) |

### Equip/Unequip

- **Equip**: Remove item from inventory, add its stat bonuses to hero, place in slot. If slot was occupied, old item returns to inventory with its bonuses removed.
- **Unequip**: Remove item from slot, subtract bonuses, return to inventory.
- **Use**: Consumables restore HP/MP and are consumed. Equipment items auto-equip.

### String Normalization

The LLM sometimes returns items as plain strings instead of structured dicts. The `_normalize_string_item()` function classifies by keyword:

- Potion/elixir/salve/tonic → `consumable` with heal 35-50
- Ether/mana → `consumable` with mana 30
- Sword/blade/axe/bow/staff/dagger/spear/gun → `weapon` with attack 5
- Armor/shield/helm/boots/robe/cloak/plate → `armor` with defense 3
- Everything else → `accessory` with attack 1, defense 1

---

## NPC Dialogue

Walking into an NPC triggers a **live AI-generated dialogue**. The backend calls the LLM with:

- **System prompt**: "You are {npc_name}, a {npc_role} in an RPG. Respond in character, 1-2 sentences."
- **Context**: Hero name, level, class, current quest, NPC's tip
- **Max tokens**: 150

The response is streamed to the dialogue overlay. Each conversation is unique.

---

## Database Schema

4 tables in PostgreSQL, all using async SQLAlchemy with JSONB for flexible game state:

### `game_sessions`

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID | Primary key |
| `status` | ENUM(`pending`, `running`, `completed`, `failed`) | Build status |
| `config` | JSONB | Build request: `{rpgType, storyboard, heroName, heroClass, customStats}` |
| `game_data` | JSONB | Compiled game: world, story, enemies, npcs, chests, map, heroStats, chars, items |
| `error_msg` | TEXT | Error message if build failed |
| `created_at` | TIMESTAMPTZ | Creation time |
| `updated_at` | TIMESTAMPTZ | Last update time |

### `build_logs`

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL | Primary key |
| `session_id` | FK → game_sessions | Parent session |
| `step` | VARCHAR(100) | Agent name (e.g., `world_builder`, `game_logic`) |
| `message` | TEXT | Progress message |
| `level` | ENUM(`info`, `success`, `agent`, `error`, `warning`) | Log level |
| `progress` | FLOAT | 0-100 percentage |

### `generated_assets`

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL | Primary key |
| `session_id` | FK → game_sessions | Parent session |
| `asset_type` | ENUM(`game_logic`, `react_ui`, `world_data`) | Code type |
| `content` | TEXT | Full source code |
| `verified` | BOOLEAN | Passed verification |
| `verify_errors` | TEXT | Verification errors (if any) |

### `live_game_states`

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL | Primary key |
| `session_id` | FK → game_sessions (unique) | One-to-one with session |
| `hero_stats` | JSONB | `{name, class, hp, maxHp, mp, maxMp, attack, defense, level, xp, xpToNext, gold, inventory, equipped, abilities, chapter}` |
| `enemies` | JSONB | Array of `{id, name, sprite, hp, attack, defense, xp, loot, taunt, isBoss, x, y, currentHp, alive}` |
| `npcs` | JSONB | Array of `{id, name, role, greeting, tip, x, y}` |
| `chests` | JSONB | Array of `{x, y, opened, loot}` |
| `player_pos` | JSONB | `{x, y}` |
| `map_grid` | JSONB | 2D array of tile strings |

---

## API Reference

### Build Endpoints

| Method | Path | Body | Description |
|--------|------|------|-------------|
| `POST` | `/api/build` | `{rpgType, storyboard, heroName, heroClass, customStats?}` | Start a new game build. Returns `{id, status, config, created_at}`. |
| `GET` | `/api/build/{id}/stream` | — | SSE stream of progress events: `{step, message, level, progress, done?}`. Heartbeat every 15s. |
| `GET` | `/api/build/{id}/status` | — | Poll current status + all build logs. |
| `GET` | `/api/build/{id}/assets` | — | Retrieve generated code artifacts (Python, TSX, world JSON). |

### Game Endpoints

| Method | Path | Body | Description |
|--------|------|------|-------------|
| `GET` | `/api/game/{id}` | — | Full game state (world + story + hero + enemies + map). |
| `POST` | `/api/game/{id}/move` | `{dx, dy}` (each -1 to 1) | Move player. Returns event type: `move`, `combat`, `dialogue`, or `chest`. |
| `POST` | `/api/game/{id}/attack` | `{enemyId, abilityIndex?}` | Attack enemy. `abilityIndex=-1` for basic attack. Returns `{log, outcome, hero, enemy, enemies}`. Outcomes: `ongoing`, `victory`, `defeat`, `chapter_complete`, `game_complete`. |
| `POST` | `/api/game/{id}/potion` | `{enemyId}` | Use potion in combat. Enemy retaliates. |
| `POST` | `/api/game/{id}/use-item` | `{itemIndex}` | Use/equip inventory item (outside combat). |
| `POST` | `/api/game/{id}/unequip` | `{slot}` | Unequip from `weapon`, `armor`, or `accessory` slot. |
| `POST` | `/api/game/{id}/dialogue` | `{npcId}` | Get live AI NPC dialogue response. |
| `POST` | `/api/game/{id}/advance-chapter` | — | Generate new map + scaled enemies for next chapter. |

### Hero Endpoint

| Method | Path | Body | Description |
|--------|------|------|-------------|
| `POST` | `/api/hero/generate` | `{rpgType}` | AI-generate a unique hero class with name, color, and stats. |

### Health

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Returns `{status: "ok"}` |
| `GET` | `/docs` | Interactive Swagger UI |

---

## Frontend Architecture

### Three Screens

**BuilderScreen** (`screens/BuilderScreen.tsx`)
- Step 1: Choose RPG type (6 presets or custom text)
- Step 2: Write storyboard (story premise textarea)
- Step 3: Create hero with 3 modes:
  - **Preset**: Warrior (STR+3 DEF+2), Mage (INT+3 MP+2), Rogue (AGI+3 LCK+2)
  - **Custom**: Name your class, pick a color, adjust stats with sliders (ATK 5-30, DEF 3-25, HP 50-150, MP 10-120)
  - **AI Generate**: LLM creates a unique class with themed stats and color
- Animated pixel hero sprites in the header

**GeneratingScreen** (`screens/GeneratingScreen.tsx`)
- Real-time SSE log viewer with color-coded entries (purple=agent, green=success, red=error, gold=warning)
- Progress bar (0-100%) with glow effect
- Agent legend showing all 8 pipeline steps
- Blinking cursor while build is in progress

**GameScreen** (`screens/GameScreen.tsx`)
- **Canvas** (600x450): Renders tile map, sprites, HP bars, idle animations at ~30fps
- **Fog of war**: Three-state visibility (visible / revealed / unexplored) with a circular vision radius around the player. Enemies and NPCs only appear within active vision. Previously explored tiles remain dimmed but visible.
- **HUD bar**: Hero name/level/class, HP bar (green/yellow/red), MP bar, XP bar, gold
- **Sidebar**: Active quest (chapter title + objective + hint), equipment slots (weapon/armor/accessory with stat badges), inventory (click to use/equip with hover effects), abilities list, controls reference
- **Overlays**: Scene intro, combat (combatant sprites + HP bars + log + action buttons), NPC dialogue (with AI typing indicator), chapter complete, victory
- **D-pad**: On-screen directional buttons for touch/mouse input
- **Keyboard**: WASD or Arrow keys for movement

### Phase Controller (`App.tsx`)

The `App` component manages three phases:
1. `builder` → render `BuilderScreen`, on submit call `POST /api/build`
2. `generating` → render `GeneratingScreen`, subscribe to SSE, show real-time progress
3. `game` → render `GameScreen` with loaded game data

On SSE completion, retries `GET /api/game/{id}` up to 3 times with backoff. On SSE error, attempts to fetch game anyway (build may have completed).

---

## LLM Provider Configuration

DungeonForge supports three LLM providers through a single `AsyncOpenAI` client interface:

| Provider | `LLM_PROVIDER` | Default Model | Base URL |
|----------|----------------|---------------|----------|
| Anthropic | `anthropic` | `claude-opus-4-5` | `https://api.anthropic.com/v1` |
| OpenAI | `openai` | `gpt-4o` | `https://api.openai.com/v1` |
| Custom | `custom` | `llama3` | `http://localhost:11434/v1` (Ollama, vLLM, LM Studio) |

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | `anthropic`, `openai`, or `custom` | `anthropic` |
| `ANTHROPIC_API_KEY` | Anthropic API key | — |
| `OPENAI_API_KEY` | OpenAI API key | — |
| `LLM_API_KEY` | Generic override (any provider) | — |
| `LLM_BASE_URL` | Override preset base URL | — |
| `LLM_MODEL` | Override preset model | — |
| `LLM_EXTRA_HEADERS` | JSON string of extra HTTP headers | — |
| `DATABASE_URL` | PostgreSQL connection string | `postgresql+asyncpg://postgres:password@localhost:5432/dungeonforge` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:5173` |

### Retry Logic

All LLM calls use exponential backoff (2s, 4s, 8s) with up to 3 retries on rate-limit, timeout, and connection errors.

### Two LLM Interfaces

1. **AsyncOpenAI client** (`agents/tools/base.py`): Used by all tools for direct LLM calls (`llm_text`, `llm_json`, `llm_code`)
2. **LiteLLMModel** (`agents/orchestrator.py`): Used by the `smolagents.ToolCallingAgent` for orchestrator-level reasoning. Configured with the same provider settings.

---

## Project Structure

```
dungeonforge/
├── docker-compose.yml
├── README.md
│
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py                         # Async Alembic environment
│   │   └── versions/
│   │       └── 001_initial.py             # Schema: 4 tables + 3 enums
│   └── app/
│       ├── main.py                        # FastAPI app + CORS + lifespan
│       ├── config.py                      # Pydantic settings (multi-provider LLM)
│       ├── database.py                    # Async SQLAlchemy engine + session
│       ├── models.py                      # ORM: GameSession, BuildLog, GeneratedAsset, LiveGameState
│       ├── schemas.py                     # Pydantic request/response schemas
│       ├── routers/
│       │   ├── build.py                   # Build pipeline + SSE streaming
│       │   ├── game.py                    # Game state CRUD + combat + chapters
│       │   └── hero.py                    # AI hero class generation
│       └── agents/
│           ├── __init__.py                # Exports GameOrchestrator + ProgressEvent
│           ├── orchestrator.py            # 9-step build pipeline
│           ├── fallback_mapgen.py         # Deterministic game logic (combat, items, maps)
│           └── tools/
│               ├── __init__.py            # Tool exports
│               ├── base.py               # AsyncOpenAI client + llm_text/json/code helpers
│               ├── world_builder_tool.py  # Step 1: World generation
│               ├── story_writer_tool.py   # Step 2: 3-chapter narrative
│               ├── character_tool.py      # Step 3: Enemies + NPCs
│               ├── item_tool.py           # Step 4: Items + abilities + loot
│               ├── game_logic_tool.py     # Step 6: Python game engine generation
│               ├── react_ui_tool.py       # Step 7: React/TSX component generation
│               ├── code_verifier_tool.py  # Steps 6b/7b: Verification + auto-fix
│               └── map_builder_tool.py    # Step 8: Procedural map + connectivity
│
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts                     # Proxy /api → backend:8000
    ├── index.html
    └── src/
        ├── main.tsx                       # React DOM root
        ├── App.tsx                        # Phase controller (builder → generating → game)
        ├── api/
        │   └── client.ts                 # Typed API client + GameData/BuildRequest types
        ├── screens/
        │   ├── BuilderScreen.tsx          # 3-step config UI (preset/custom/AI hero)
        │   ├── GeneratingScreen.tsx       # SSE progress viewer
        │   └── GameScreen.tsx             # Canvas game + HUD + combat + overlays
        └── styles/
            └── global.css                 # CSS variables, keyframes, RPG button styles
```

---

## Quick Start

### Option A — Docker Compose (recommended)

```bash
# 1. Clone and configure
git clone <repo-url> && cd dungeonforge
cp backend/.env.example backend/.env
# Edit backend/.env — set ANTHROPIC_API_KEY (or OPENAI_API_KEY + LLM_PROVIDER=openai)

# 2. Launch everything
docker compose up --build

# Frontend: http://localhost:5173
# Backend:  http://localhost:8000/docs
```

### Option B — Local Development

```bash
# Terminal 1: PostgreSQL
docker run -d --name pg \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=dungeonforge \
  -p 5432:5432 postgres:16

# Terminal 2: Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # set your API key
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Terminal 3: Frontend
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, choose an RPG type, name your hero, and click "Forge Your World".

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Agent Framework | smolagents `ToolCallingAgent` + `LiteLLMModel` | Orchestrates 8 specialized tools |
| LLM | Anthropic Claude (default) / OpenAI / Custom | Generates world, story, code, dialogue |
| LLM Client | `AsyncOpenAI` with exponential backoff retry | All tool-level LLM calls |
| Backend | FastAPI 0.111 + uvicorn | Async HTTP API + SSE streaming |
| Database | PostgreSQL 16 + SQLAlchemy 2 async + asyncpg | Game state persistence (JSONB) |
| Migrations | Alembic (async) | Schema versioning |
| Streaming | Server-Sent Events (SSE) via `sse-starlette` | Real-time build progress |
| Frontend | React 18 + TypeScript 5 + Vite 5 | UI framework |
| Rendering | HTML5 Canvas 2D (pure, no game library) | 8-bit pixel-art game rendering |
| Validation | Pydantic v2 | Request/response schemas |
| Containerization | Docker + Docker Compose | One-command deployment |

---

## Gameplay Reference

| Controls | Action |
|----------|--------|
| WASD / Arrow keys | Move player |
| Walk into red sprite | Start combat |
| Walk into blue sprite | Talk to NPC (AI dialogue) |
| Walk into gold chest | Open chest (loot + gold) |
| Click inventory item | Use consumable / equip gear |
| Click [X] on equipment | Unequip item |
| Combat: Attack button | Basic attack |
| Combat: Ability button | Special ability (costs MP) |
| Combat: Potion button | Use healing potion |

### Hero Classes

| Class | ATK | DEF | HP | MP | Playstyle |
|-------|-----|-----|----|----|-----------|
| Warrior | 18 | 12 | 100 | 30 | Tank — high attack and defense |
| Mage | 12 | 6 | 70 | 100 | Glass cannon — powerful abilities |
| Rogue | 15 | 9 | 85 | 50 | Balanced — moderate everything |
| Custom | 5-30 | 3-25 | 50-150 | 10-120 | Player-defined via sliders |
| AI-Generated | Varies | Varies | Varies | Varies | LLM creates a unique themed class |
