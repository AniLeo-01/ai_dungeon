"""Tool 4 — Item Forge: starting items, abilities, chest loot."""

import json
from smolagents import Tool
from .base import llm_json


class ItemForgeTool(Tool):
    name        = "item_forge"
    description = (
        "Creates starting inventory (structured items with type/stats), "
        "special abilities (with MP cost and damage), "
        "and chest loot for the RPG. Returns a JSON string."
    )
    inputs = {
        "hero_class": {"type": "string", "description": "warrior | mage | rogue"},
        "rpg_type":   {"type": "string", "description": "RPG genre/type"},
    }
    output_type = "string"

    async def forward(self, hero_class: str, rpg_type: str) -> str:
        data = await llm_json(
            "You are an RPG item and ability designer creating balanced, thematic gear. "
            "Items MUST have structured data with type and stats like Diablo.",
            f"""Hero class: {hero_class}, World type: {rpg_type}

Return JSON with structured items. Each item MUST have: name, type, and stats.

Item types: "weapon" (has attack bonus), "armor" (has defense bonus),
"consumable" (has heal or mana restore), "accessory" (has misc stat bonus).

{{
  "startingItems": [
    {{"name": "Iron Sword", "type": "weapon", "attack": 5, "description": "A sturdy blade"}},
    {{"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"}},
    {{"name": "Leather Vest", "type": "armor", "defense": 3, "description": "Basic protection"}}
  ],
  "abilities": [
    {{"name": "AbilityName", "cost": 10, "damage": 20, "description": "short desc"}},
    {{"name": "AbilityName", "cost": 15, "damage": 30, "description": "short desc"}}
  ],
  "chestLoot": [
    {{"name": "Steel Armor", "type": "armor", "defense": 5, "description": "Sturdy plate"}},
    {{"name": "Magic Ring", "type": "accessory", "attack": 2, "defense": 2, "description": "Enchanted ring"}},
    {{"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"}},
    {{"name": "Mana Potion", "type": "consumable", "mana": 30, "description": "Restores 30 MP"}},
    {{"name": "Flame Sword", "type": "weapon", "attack": 8, "description": "Burns with fire"}}
  ]
}}

IMPORTANT:
- At least 2 consumables in chestLoot (health + mana)
- At least 1 weapon and 1 armor in chestLoot
- Starting items MUST include 1 consumable (health potion type)
- All names should be thematic to the {rpg_type} world
- Weapons: attack bonus 3-12, Armor: defense bonus 2-8, Consumables: heal 25-60 or mana 20-50
""",
            max_tokens=800,
        )
        defaults = {
            "startingItems": [
                {"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"},
                {"name": "Iron Sword", "type": "weapon", "attack": 5, "description": "A sturdy blade"},
                {"name": "Leather Armor", "type": "armor", "defense": 3, "description": "Basic protection"},
            ],
            "abilities": [
                {"name": "Power Strike", "cost": 10, "damage": 20, "description": "A devastating blow"},
                {"name": "Fury Slash",   "cost": 15, "damage": 30, "description": "A whirlwind of slashes"},
            ],
            "chestLoot": [
                {"name": "Steel Armor", "type": "armor", "defense": 5, "description": "Sturdy plate armor"},
                {"name": "Magic Ring", "type": "accessory", "attack": 2, "defense": 2, "description": "Enchanted ring"},
                {"name": "Health Potion", "type": "consumable", "heal": 35, "description": "Restores 35 HP"},
                {"name": "Mana Potion", "type": "consumable", "mana": 30, "description": "Restores 30 MP"},
                {"name": "Ancient Scroll", "type": "consumable", "mana": 40, "description": "Restores 40 MP"},
            ],
        }
        # Merge LLM output, normalizing items to structured format
        for key in ("startingItems", "chestLoot"):
            items = data.get(key, [])
            if items:
                normalized = []
                for it in items:
                    if isinstance(it, str):
                        normalized.append(_normalize_string_item(it))
                    elif isinstance(it, dict) and "name" in it:
                        if "type" not in it:
                            it["type"] = _guess_item_type(it["name"])
                        normalized.append(it)
                if normalized:
                    defaults[key] = normalized
        if data.get("abilities"):
            defaults["abilities"] = data["abilities"]
        # Ensure at least one consumable in starting items
        has_consumable = any(
            it.get("type") == "consumable" for it in defaults["startingItems"]
        )
        if not has_consumable:
            defaults["startingItems"].insert(0, {
                "name": "Health Potion", "type": "consumable",
                "heal": 35, "description": "Restores 35 HP",
            })
        return json.dumps(defaults)


def _guess_item_type(name: str) -> str:
    low = name.lower()
    if any(w in low for w in ("sword", "blade", "axe", "bow", "staff", "wand",
                               "dagger", "spear", "hammer", "mace", "baton",
                               "gun", "rifle", "pistol", "disruptor")):
        return "weapon"
    if any(w in low for w in ("armor", "shield", "helm", "helmet", "boots",
                               "gauntlet", "vest", "robe", "cloak", "plate",
                               "implant", "stabilizer")):
        return "armor"
    if any(w in low for w in ("potion", "elixir", "ether", "scroll", "herb",
                               "salve", "tonic", "medicine", "stim")):
        return "consumable"
    if any(w in low for w in ("ring", "amulet", "necklace", "charm", "pendant",
                               "coil", "circlet", "orb", "gem", "crystal")):
        return "accessory"
    return "accessory"
