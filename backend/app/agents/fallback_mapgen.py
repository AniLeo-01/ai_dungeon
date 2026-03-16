"""
agents/fallback_mapgen.py
Built-in map + state builder — used when the AI-generated game_logic
module fails to execute. Guarantees a fully playable fallback.
Uses procedural random generation for unique maps each run.
"""
import random, copy

MAP_WIDTH  = 20
MAP_HEIGHT = 15

CLASS_STATS = {
    "warrior": {"attack": 18, "defense": 12},
    "mage":    {"attack": 12, "defense": 6},
    "rogue":   {"attack": 15, "defense": 9},
}


def _random_walkable_pos(grid: list, used: set) -> tuple[int, int]:
    """Find a random walkable position not in `used`."""
    H, W = len(grid), len(grid[0])
    for _ in range(200):
        x, y = random.randint(1, W - 2), random.randint(1, H - 2)
        if grid[y][x] != "WALL" and (x, y) not in used:
            used.add((x, y))
            return x, y
    # Desperate fallback: scan for any walkable
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            if grid[y][x] != "WALL" and (x, y) not in used:
                used.add((x, y))
                return x, y
    return 10, 7


def generate_map(theme: str = "dungeon") -> list:
    """Generate a verified map using the MapBuilderTool's algorithms."""
    from app.agents.tools.map_builder_tool import (
        _generate_map, _ensure_connectivity, _flood_fill, PLAYER_START,
    )
    for _ in range(5):
        grid = _generate_map(theme)
        grid = _ensure_connectivity(grid, PLAYER_START)
        reachable = _flood_fill(grid, PLAYER_START)
        if len(reachable) >= 30:
            return grid
    return grid


def build_enemies(char_data: dict) -> list:
    enemies = []
    grid = generate_map()  # temporary grid for position validation
    used: set = set()
    regulars = [e for e in char_data.get("enemies", []) if not e.get("isBoss")]
    bosses = [e for e in char_data.get("enemies", []) if e.get("isBoss")]

    for i, e in enumerate(regulars):
        x, y = _random_walkable_pos(grid, used)
        enemies.append({**e, "id": i, "x": x, "y": y, "currentHp": e["hp"], "alive": True})

    for boss in bosses:
        x, y = _random_walkable_pos(grid, used)
        enemies.append({**boss, "id": 99, "x": x, "y": y, "currentHp": boss["hp"], "alive": True})

    return enemies


def build_npcs(char_data: dict) -> list:
    grid = generate_map()
    used: set = set()
    return [
        {**n, "id": i, "x": (pos := _random_walkable_pos(grid, used))[0], "y": pos[1]}
        for i, n in enumerate(char_data.get("npcs", []))
    ]


def build_chests(item_data: dict) -> list:
    grid = generate_map()
    used: set = set()
    loot = item_data.get("chestLoot", [])
    # Ensure minimum 3 chests, at least 1 with a consumable
    default_loot = [
        {"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"},
        {"name": "Mana Potion", "type": "consumable", "mana": 30, "description": "Restores 30 MP"},
        {"name": "Gold Coins", "type": "consumable", "heal": 0, "description": "Shiny coins"},
    ]
    if not loot:
        loot = default_loot
    num_chests = max(len(loot), 3)
    chests = []
    for i in range(num_chests):
        x, y = _random_walkable_pos(grid, used)
        chest_loot = loot[i] if i < len(loot) else default_loot[i % len(default_loot)]
        # Normalize string loot
        if isinstance(chest_loot, str):
            chest_loot = _normalize_string_item(chest_loot)
        chests.append({
            "x": x, "y": y, "opened": False,
            "loot": chest_loot,
        })
    return chests


def make_hero_stats(hero_name: str, hero_class: str, item_data: dict) -> dict:
    cs = CLASS_STATS.get(hero_class, CLASS_STATS["warrior"])
    # Normalize starting items to structured format
    raw_items = item_data.get("startingItems", [
        {"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"},
        {"name": "Iron Sword", "type": "weapon", "attack": 5, "description": "A sturdy blade"},
    ])
    items = []
    for it in raw_items:
        if isinstance(it, str):
            items.append(_normalize_string_item(it))
        elif isinstance(it, dict):
            items.append(it)
        else:
            items.append({"name": str(it), "type": "accessory"})
    return {
        "name":      hero_name, "class": hero_class,
        "hp":        100, "maxHp": 100, "mp": 50, "maxMp": 50,
        "attack":    cs["attack"], "defense": cs["defense"],
        "level":     1, "xp": 0, "xpToNext": 100, "gold": 50,
        "inventory": items,
        "equipped":  {"weapon": None, "armor": None, "accessory": None},
        "abilities": item_data.get("abilities", []), "chapter": 0,
    }


def _normalize_string_item(name: str) -> dict:
    """Convert a plain string item name to a structured item dict."""
    low = name.lower()
    if any(w in low for w in ("potion", "elixir", "salve", "tonic", "stim")):
        heal = 50 if "elixir" in low else 35
        return {"name": name, "type": "consumable", "heal": heal, "description": f"Restores {heal} HP"}
    if any(w in low for w in ("ether", "mana")):
        return {"name": name, "type": "consumable", "mana": 30, "description": "Restores 30 MP"}
    if any(w in low for w in ("sword", "blade", "axe", "bow", "staff", "wand",
                               "dagger", "spear", "hammer", "mace", "baton",
                               "gun", "rifle", "pistol", "disruptor")):
        return {"name": name, "type": "weapon", "attack": 5, "description": "A reliable weapon"}
    if any(w in low for w in ("armor", "shield", "helm", "helmet", "boots",
                               "gauntlet", "vest", "robe", "cloak", "plate", "implant")):
        return {"name": name, "type": "armor", "defense": 3, "description": "Provides protection"}
    return {"name": name, "type": "accessory", "attack": 1, "defense": 1, "description": "A curious trinket"}


def roll_player_damage(hero_attack, enemy_defense):
    return max(1, hero_attack - enemy_defense + random.randint(0, 7))

def roll_ability_damage(ability_damage, enemy_defense):
    return max(1, ability_damage - enemy_defense + random.randint(0, 5))

def roll_enemy_damage(enemy_attack, hero_defense):
    return max(1, enemy_attack - hero_defense + random.randint(0, 5))

def apply_victory_rewards(hero, enemy):
    hero = copy.deepcopy(hero)
    xp_gain, gold_gain = enemy.get("xp", 20), enemy.get("xp", 20) // 2
    hero["xp"] += xp_gain; hero["gold"] += gold_gain
    if enemy.get("loot"):
        loot = enemy["loot"]
        if isinstance(loot, str):
            loot = _normalize_string_item(loot)
        hero["inventory"].append(loot)
    levelled = False
    if hero["xp"] >= hero["xpToNext"]:
        levelled = True
        hero["xp"] -= hero["xpToNext"]; hero["xpToNext"] += 50; hero["level"] += 1
        hero["attack"] += 2; hero["defense"] += 1; hero["maxHp"] += 10
        hero["hp"] = min(hero["hp"] + 10, hero["maxHp"])
    return hero, gold_gain, levelled

def apply_potion(hero, heal=35):
    hero = copy.deepcopy(hero)
    inv = hero["inventory"]
    # Find a consumable with heal
    idx = -1
    for i, item in enumerate(inv):
        if isinstance(item, dict):
            if item.get("type") == "consumable" and item.get("heal", 0) > 0:
                idx = i; heal = item["heal"]; break
        elif isinstance(item, str):
            if "potion" in item.lower() or "elixir" in item.lower():
                idx = i; break
    if idx < 0: return None
    inv.pop(idx); hero["hp"] = min(hero["maxHp"], hero["hp"] + heal)
    return hero


def use_item(hero, item_index):
    """Use/consume an inventory item by index. Returns (hero, message) or (None, error)."""
    hero = copy.deepcopy(hero)
    inv = hero["inventory"]
    if item_index < 0 or item_index >= len(inv):
        return None, "Invalid item"
    item = inv[item_index]

    # Handle legacy string items
    if isinstance(item, str):
        item = _normalize_string_item(item)
        inv[item_index] = item

    item_type = item.get("type", "")
    item_name = item.get("name", "Unknown")

    # Consumables — use and remove
    if item_type == "consumable":
        heal = item.get("heal", 0)
        mana = item.get("mana", 0)
        if heal and hero["hp"] >= hero["maxHp"] and not mana:
            return None, "HP is already full"
        if mana and hero["mp"] >= hero["maxMp"] and not heal:
            return None, "MP is already full"
        if heal and hero["hp"] >= hero["maxHp"] and mana and hero["mp"] >= hero["maxMp"]:
            return None, "HP and MP are already full"
        inv.pop(item_index)
        msgs = []
        if heal:
            hero["hp"] = min(hero["maxHp"], hero["hp"] + heal)
            msgs.append(f"+{heal} HP")
        if mana:
            hero["mp"] = min(hero["maxMp"], hero["mp"] + mana)
            msgs.append(f"+{mana} MP")
        return hero, f"💊 Used {item_name}: {', '.join(msgs)}!"

    # Equipment — equip it
    if item_type in ("weapon", "armor", "accessory"):
        return equip_item(hero, item_index)

    return None, "This item can't be used"


def equip_item(hero, item_index):
    """Equip a weapon/armor/accessory. Swaps with currently equipped item. Returns (hero, msg)."""
    hero = copy.deepcopy(hero) if not isinstance(hero, dict) else hero
    inv = hero["inventory"]
    if item_index < 0 or item_index >= len(inv):
        return None, "Invalid item"
    item = inv[item_index]
    if isinstance(item, str):
        item = _normalize_string_item(item)

    slot = item.get("type", "")
    if slot not in ("weapon", "armor", "accessory"):
        return None, "This item can't be equipped"

    item_name = item.get("name", "Unknown")

    # Ensure equipped dict exists
    if "equipped" not in hero:
        hero["equipped"] = {"weapon": None, "armor": None, "accessory": None}

    old_item = hero["equipped"].get(slot)

    # Unequip old — remove stat bonuses, put back in inventory
    if old_item:
        hero["attack"]  -= old_item.get("attack", 0)
        hero["defense"] -= old_item.get("defense", 0)
        inv.append(old_item)

    # Remove new item from inventory
    inv.pop(item_index)

    # Equip new — apply stat bonuses
    hero["attack"]  += item.get("attack", 0)
    hero["defense"] += item.get("defense", 0)
    hero["equipped"][slot] = item

    msg = f"⚔️ Equipped {item_name}"
    if old_item:
        msg += f" (swapped {old_item['name']})"
    bonuses = []
    if item.get("attack"): bonuses.append(f"+{item['attack']} ATK")
    if item.get("defense"): bonuses.append(f"+{item['defense']} DEF")
    if bonuses:
        msg += f" [{', '.join(bonuses)}]"
    return hero, msg


def unequip_item(hero, slot):
    """Unequip an item from a slot. Returns (hero, msg) or (None, error)."""
    hero = copy.deepcopy(hero)
    equipped = hero.get("equipped", {})
    item = equipped.get(slot)
    if not item:
        return None, "Nothing equipped in that slot"
    hero["attack"]  -= item.get("attack", 0)
    hero["defense"] -= item.get("defense", 0)
    hero["inventory"].append(item)
    hero["equipped"][slot] = None
    return hero, f"Unequipped {item['name']}"

def respawn_hero(hero):
    hero = copy.deepcopy(hero); hero["hp"] = hero["maxHp"]; return hero

def open_chest(hero, chest):
    hero = copy.deepcopy(hero)
    loot = chest["loot"]
    # Normalize string loot to structured item
    if isinstance(loot, str):
        if loot.lower() in ("gold coins", "gold", "coins"):
            hero["gold"] += 50
        else:
            loot = _normalize_string_item(loot)
            hero["inventory"].append(loot)
    elif isinstance(loot, dict):
        hero["inventory"].append(loot)
    hero["gold"] += 25
    return hero
