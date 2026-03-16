"""
routers/game.py
GET  /api/game/{id}              — full game state
POST /api/game/{id}/move         — move player
POST /api/game/{id}/attack       — combat attack / ability
POST /api/game/{id}/potion       — use potion in combat
POST /api/game/{id}/use-item     — use/equip inventory item
POST /api/game/{id}/unequip      — unequip item from slot
POST /api/game/{id}/dialogue     — NPC AI dialogue
POST /api/game/{id}/advance-chapter — advance to next chapter (new map)
"""

from __future__ import annotations
import copy, json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database  import get_db
from app.models    import GameSession, LiveGameState, BuildStatus
from app.schemas   import MoveRequest, AttackRequest, PotionRequest, UseItemRequest, UnequipRequest, DialogueRequest
from app.agents.tools.base import llm_text
from app.agents import fallback_mapgen as fm
from app.agents.tools.map_builder_tool import MapBuilderTool

router = APIRouter(prefix="/api/game", tags=["game"])

PLAYER_START = {"x": 10, "y": 7}


# ═══════════════════════════════════════════════════════
# GET /api/game/{id}  — return full game state
# ═══════════════════════════════════════════════════════

@router.get("/{session_id}")
async def get_game(session_id: str, db: AsyncSession = Depends(get_db)):
    gs = await _load_state(db, session_id)
    session = await _load_session(db, session_id)
    return {
        **session.game_data,
        "heroStats":  gs.hero_stats,
        "enemies":    gs.enemies,
        "npcs":       gs.npcs,
        "chests":     gs.chests,
        "playerPos":  gs.player_pos,
        "map":        gs.map_grid,
    }


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/move
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/move")
async def move_player(
    session_id: str,
    body: MoveRequest,
    db: AsyncSession = Depends(get_db),
):
    gs = await _load_state(db, session_id)
    pos = gs.player_pos
    nx, ny = pos["x"] + body.dx, pos["y"] + body.dy

    grid = gs.map_grid
    H, W = len(grid), len(grid[0])

    if not (0 <= nx < W and 0 <= ny < H):
        return {"ok": False, "msg": "Out of bounds"}
    if grid[ny][nx] == "WALL":
        return {"ok": False, "msg": "Blocked"}

    # Enemy collision
    enemy = next((e for e in gs.enemies if e["alive"] and e["x"] == nx and e["y"] == ny), None)
    if enemy:
        return {"ok": True, "event": "combat", "enemy": enemy}

    # NPC collision
    npc = next((n for n in gs.npcs if n["x"] == nx and n["y"] == ny), None)
    if npc:
        return {"ok": True, "event": "dialogue", "npc": npc}

    # Chest collision
    chest = next((c for c in gs.chests if not c["opened"] and c["x"] == nx and c["y"] == ny), None)
    if chest:
        hero = fm.open_chest(gs.hero_stats, chest)
        chests = [{**c, "opened": True} if c["x"] == nx and c["y"] == ny else c for c in gs.chests]
        gs.hero_stats = hero
        gs.chests     = chests
        gs.player_pos = {"x": nx, "y": ny}
        await db.commit()
        return {"ok": True, "event": "chest", "loot": chest["loot"],
                "hero": hero, "chests": chests, "playerPos": gs.player_pos}

    # Normal move
    msg = ""
    tile = grid[ny][nx]
    if tile == "DOOR":  msg = "🚪 You pass through the door..."
    if tile == "WATER": msg = "💧 The water slows your steps..."

    gs.player_pos = {"x": nx, "y": ny}
    await db.commit()
    return {"ok": True, "event": "move", "playerPos": gs.player_pos, "tile": tile, "msg": msg}


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/attack
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/attack")
async def attack(
    session_id: str,
    body: AttackRequest,
    db: AsyncSession = Depends(get_db),
):
    gs      = await _load_state(db, session_id)
    hero    = copy.deepcopy(gs.hero_stats)
    enemies = copy.deepcopy(gs.enemies)

    enemy = next((e for e in enemies if e["id"] == body.enemyId and e["alive"]), None)
    if not enemy:
        raise HTTPException(404, "Enemy not found")

    log, outcome, levelled, gold_gain = [], "ongoing", False, 0

    # Player turn
    if body.abilityIndex >= 0 and body.abilityIndex < len(hero.get("abilities", [])):
        ab = hero["abilities"][body.abilityIndex]
        if hero["mp"] < ab["cost"]:
            raise HTTPException(400, "Not enough MP")
        dmg = fm.roll_ability_damage(ab["damage"], enemy["defense"])
        hero["mp"] -= ab["cost"]
        log.append(f"✨ {hero['name']} uses {ab['name']}: {dmg} damage!")
    else:
        dmg = fm.roll_player_damage(hero["attack"], enemy["defense"])
        log.append(f"⚔️ {hero['name']} attacks: {dmg} damage!")

    enemy["currentHp"] -= dmg

    if enemy["currentHp"] <= 0:
        enemy["alive"] = False
        outcome = "victory"
        hero, gold_gain, levelled = fm.apply_victory_rewards(hero, enemy)
        log.append(f"💀 {enemy['name']} defeated! +{enemy['xp']} XP, +{gold_gain} Gold")
        if levelled:
            log.append("⬆️ LEVEL UP!")
        # Boss kill → chapter completion
        if enemy.get("isBoss"):
            session = await _load_session(db, session_id)
            chapters = (session.game_data or {}).get("story", {}).get("chapters", [])
            current_ch = hero.get("chapter", 0)
            if current_ch + 1 >= len(chapters):
                outcome = "game_complete"
                victory_msg = (session.game_data or {}).get("story", {}).get("victory", "You have conquered the darkness!")
                log.append(f"🏆 {victory_msg}")
            else:
                outcome = "chapter_complete"
                next_ch = chapters[current_ch + 1] if current_ch + 1 < len(chapters) else {}
                log.append(f"📖 Chapter complete! Next: {next_ch.get('title', 'Unknown')}")
    else:
        # Enemy turn
        e_dmg = fm.roll_enemy_damage(enemy["attack"], hero["defense"])
        hero["hp"] -= e_dmg
        log.append(f"💢 {enemy['name']} attacks: {e_dmg} damage!")
        if hero["hp"] <= 0:
            outcome = "defeat"
            log += ["💀 You have been defeated...", "🔄 Respawning..."]
            hero = fm.respawn_hero(hero)
            gs.player_pos = copy.deepcopy(PLAYER_START)

    # Update enemies list
    enemies = [{**e} if e["id"] != body.enemyId else enemy for e in enemies]

    gs.hero_stats = hero
    gs.enemies    = enemies
    await db.commit()

    return {"ok": True, "log": log, "outcome": outcome, "hero": hero,
            "enemy": enemy, "enemies": enemies, "levelled": levelled,
            "goldGain": gold_gain, "playerPos": gs.player_pos}


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/potion
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/potion")
async def use_potion(
    session_id: str,
    body: PotionRequest,
    db: AsyncSession = Depends(get_db),
):
    gs   = await _load_state(db, session_id)
    hero = fm.apply_potion(gs.hero_stats)
    if hero is None:
        raise HTTPException(400, "No potions available")

    enemies = copy.deepcopy(gs.enemies)
    enemy   = next((e for e in enemies if e["id"] == body.enemyId and e["alive"]), None)

    log, outcome = ["💊 Used potion: +35 HP!"], "ongoing"

    if enemy:
        e_dmg = fm.roll_enemy_damage(enemy["attack"], hero["defense"])
        hero["hp"] -= e_dmg
        log.append(f"💢 {enemy['name']} attacks: {e_dmg} damage!")
        if hero["hp"] <= 0:
            outcome = "defeat"
            log += ["💀 You have been defeated...", "🔄 Respawning..."]
            hero = fm.respawn_hero(hero)
            gs.player_pos = copy.deepcopy(PLAYER_START)

    gs.hero_stats = hero
    await db.commit()

    return {"ok": True, "log": log, "outcome": outcome,
            "hero": hero, "enemy": enemy, "playerPos": gs.player_pos}


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/use-item — use inventory item (map)
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/use-item")
async def use_item(
    session_id: str,
    body: UseItemRequest,
    db: AsyncSession = Depends(get_db),
):
    gs = await _load_state(db, session_id)
    hero, msg = fm.use_item(gs.hero_stats, body.itemIndex)
    if hero is None:
        raise HTTPException(400, msg)
    gs.hero_stats = hero
    await db.commit()
    return {"ok": True, "msg": msg, "hero": hero}


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/unequip — unequip item from slot
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/unequip")
async def unequip(
    session_id: str,
    body: UnequipRequest,
    db: AsyncSession = Depends(get_db),
):
    gs = await _load_state(db, session_id)
    hero, msg = fm.unequip_item(gs.hero_stats, body.slot)
    if hero is None:
        raise HTTPException(400, msg)
    gs.hero_stats = hero
    await db.commit()
    return {"ok": True, "msg": msg, "hero": hero}


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/dialogue — live AI NPC response
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/dialogue")
async def npc_dialogue(
    session_id: str,
    body: DialogueRequest,
    db: AsyncSession = Depends(get_db),
):
    gs      = await _load_state(db, session_id)
    session = await _load_session(db, session_id)
    npc     = next((n for n in gs.npcs if n["id"] == body.npcId), None)
    if not npc:
        raise HTTPException(404, "NPC not found")

    world = session.game_data.get("world", {}) if session.game_data else {}
    hero  = gs.hero_stats

    response = await llm_text(
        f"You are {npc['name']}, a {npc['role']} in an RPG. Respond in character, 1-2 sentences.",
        f"Hero {hero['name']} (Level {hero['level']} {hero['class']}) approaches. "
        f"Quest: {world.get('mainQuest', 'save the world')}. "
        f"Your tip: {npc.get('tip', 'Be careful out there.')}",
        150,
    )
    return {"ok": True, "response": response, "npc": npc}


# ═══════════════════════════════════════════════════════
# POST /api/game/{id}/advance-chapter — generate new map for next chapter
# ═══════════════════════════════════════════════════════

@router.post("/{session_id}/advance-chapter")
async def advance_chapter(
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    gs = await _load_state(db, session_id)
    session = await _load_session(db, session_id)
    hero = copy.deepcopy(gs.hero_stats)
    game_data = session.game_data or {}

    chapters = game_data.get("story", {}).get("chapters", [])
    current_ch = hero.get("chapter", 0)
    next_ch = current_ch + 1

    if next_ch >= len(chapters):
        raise HTTPException(400, "No more chapters — game is complete")

    # Advance chapter counter
    hero["chapter"] = next_ch
    # Restore HP/MP for new chapter
    hero["hp"] = hero["maxHp"]
    hero["mp"] = hero["maxMp"]

    # Get character/item data from the original game_data
    chars = game_data.get("chars", {})
    items = game_data.get("items", {})

    # Scale enemies for this chapter (enemies get tougher each chapter)
    char_enemies = chars.get("enemies", game_data.get("_original_enemies", []))
    char_npcs = chars.get("npcs", game_data.get("_original_npcs", []))
    scale = 1.0 + next_ch * 0.4  # 40% harder per chapter

    # Generate new verified map
    theme = game_data.get("world", {}).get("theme", "dungeon")
    n_enemies = max(len(char_enemies), 3)
    n_npcs = max(len(char_npcs), 2)
    n_chests = max(len(items.get("chestLoot", [])), 3)

    map_tool = MapBuilderTool()
    map_result = json.loads(map_tool.forward(theme, n_enemies, n_npcs, n_chests))

    map_grid = map_result["map"]
    player_pos = map_result["playerPos"]
    enemy_positions = map_result["enemyPositions"]
    npc_positions = map_result["npcPositions"]
    chest_positions = map_result["chestPositions"]

    # Build scaled enemies at new positions
    enemies = []
    for i, e in enumerate(char_enemies):
        pos = enemy_positions[i] if i < len(enemy_positions) else {"x": 5, "y": 5}
        scaled_hp = int(e.get("hp", 40) * scale)
        scaled_atk = int(e.get("attack", 8) * scale)
        scaled_def = int(e.get("defense", 4) * scale)
        scaled_xp = int(e.get("xp", 20) * scale)
        enemies.append({
            **e, "id": i,
            "x": pos["x"], "y": pos["y"],
            "hp": scaled_hp, "attack": scaled_atk,
            "defense": scaled_def, "xp": scaled_xp,
            "currentHp": scaled_hp, "alive": True,
        })

    # Build NPCs at new positions
    npcs = []
    for i, n in enumerate(char_npcs):
        pos = npc_positions[i] if i < len(npc_positions) else {"x": 3, "y": 3}
        npcs.append({**n, "id": i, "x": pos["x"], "y": pos["y"]})

    # Build chests at new positions
    loot_pool = items.get("chestLoot", [])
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
            chest_loot = fm._normalize_string_item(chest_loot)
        chests.append({"x": pos["x"], "y": pos["y"], "opened": False, "loot": chest_loot})

    # Persist new state
    gs.hero_stats = hero
    gs.enemies = enemies
    gs.npcs = npcs
    gs.chests = chests
    gs.map_grid = map_grid
    gs.player_pos = player_pos
    await db.commit()

    chapter_info = chapters[next_ch] if next_ch < len(chapters) else {}

    return {
        "ok": True,
        "chapter": next_ch,
        "chapterTitle": chapter_info.get("title", f"Chapter {next_ch + 1}"),
        "chapterObjective": chapter_info.get("objective", ""),
        "chapterHint": chapter_info.get("hint", ""),
        "hero": hero,
        "enemies": enemies,
        "npcs": npcs,
        "chests": chests,
        "map": map_grid,
        "playerPos": player_pos,
    }


# ── Helpers ──────────────────────────────────────────────

async def _load_state(db: AsyncSession, session_id: str) -> LiveGameState:
    result = await db.execute(
        select(LiveGameState).where(LiveGameState.session_id == session_id)
    )
    gs = result.scalar_one_or_none()
    if not gs:
        raise HTTPException(404, "Game state not found — build may still be running")
    return gs


async def _load_session(db: AsyncSession, session_id: str) -> GameSession:
    result = await db.execute(
        select(GameSession).where(GameSession.id == session_id)
    )
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(404, "Session not found")
    return s
