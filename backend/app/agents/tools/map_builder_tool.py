"""
Tool 8 — Map Builder & Verifier
Generates a verified 20×15 tile map with guaranteed connectivity.
Uses procedural generation + flood-fill verification + auto-repair.
The player start and all entity positions are guaranteed reachable.
"""

import random
from collections import deque
from smolagents import Tool

MAP_WIDTH = 20
MAP_HEIGHT = 15
PLAYER_START = (10, 7)

# Only WALL blocks movement
WALKABLE_TILES = {"GRASS", "WATER", "DUNGEON", "DOOR", "CHEST"}


class MapBuilderTool(Tool):
    name = "map_builder"
    description = (
        "Generates a verified 20×15 RPG tile map with guaranteed connectivity. "
        "All walkable tiles are reachable from the player start. "
        "Returns the map grid, player start, and entity positions."
    )
    inputs = {
        "theme": {"type": "string", "description": "Map theme: dungeon | forest | cave | castle"},
        "num_enemies": {"type": "integer", "description": "Number of enemy positions to generate"},
        "num_npcs": {"type": "integer", "description": "Number of NPC positions to generate"},
        "num_chests": {"type": "integer", "description": "Number of chest positions to generate"},
    }
    output_type = "string"

    def forward(self, theme: str, num_enemies: int, num_npcs: int, num_chests: int) -> str:
        import json

        # Generate and verify map (up to 5 attempts)
        for _ in range(5):
            grid = _generate_map(theme)
            grid = _ensure_connectivity(grid, PLAYER_START)
            reachable = _flood_fill(grid, PLAYER_START)
            if len(reachable) >= 30:  # enough walkable space
                break

        # Place entities on verified reachable tiles
        used = {PLAYER_START}
        enemy_positions = _pick_positions(reachable, used, num_enemies)
        npc_positions = _pick_positions(reachable, used, num_npcs)
        chest_positions = _pick_positions(reachable, used, num_chests)

        # Mark chest tiles on map
        for cx, cy in chest_positions:
            grid[cy][cx] = "CHEST"

        return json.dumps({
            "map": grid,
            "playerPos": {"x": PLAYER_START[0], "y": PLAYER_START[1]},
            "enemyPositions": [{"x": x, "y": y} for x, y in enemy_positions],
            "npcPositions": [{"x": x, "y": y} for x, y in npc_positions],
            "chestPositions": [{"x": x, "y": y} for x, y in chest_positions],
            "walkableTileCount": len(reachable),
        })


# ── Map generation ────────────────────────────────────────

def _generate_map(theme: str) -> list[list[str]]:
    """Procedurally generate a 20×15 tile map."""
    W, H = MAP_WIDTH, MAP_HEIGHT
    grid = [["GRASS"] * W for _ in range(H)]

    # Border walls
    for x in range(W):
        grid[0][x] = grid[H - 1][x] = "WALL"
    for y in range(H):
        grid[y][0] = grid[y][W - 1] = "WALL"

    # Generate rooms
    rooms = _place_rooms(grid, theme)

    # Punch doors in every room wall
    _add_doors(grid, rooms)

    # Scatter decoration
    _scatter_water(grid, theme)

    # Ensure player start is walkable
    px, py = PLAYER_START
    if grid[py][px] == "WALL":
        grid[py][px] = "GRASS"

    return grid


def _place_rooms(grid: list, theme: str) -> list[tuple[int, int, int, int]]:
    """Place 3-5 non-overlapping rooms. Returns list of (rx, ry, rw, rh)."""
    W, H = MAP_WIDTH, MAP_HEIGHT
    rooms = []

    fill_map = {
        "dungeon": "DUNGEON", "castle": "DUNGEON", "crypt": "DUNGEON",
        "forest": "GRASS", "swamp": "GRASS", "jungle": "GRASS",
        "cave": "DUNGEON", "mine": "DUNGEON",
    }
    fill = fill_map.get(theme, "DUNGEON")

    for _ in range(random.randint(3, 5)):
        # Try to find non-overlapping placement
        for _attempt in range(20):
            rw = random.randint(4, 7)
            rh = random.randint(4, 6)
            rx = random.randint(2, W - rw - 2)
            ry = random.randint(2, H - rh - 2)

            # Check overlap with existing rooms (with 1-tile buffer)
            overlap = False
            for orx, ory, orw, orh in rooms:
                if (rx - 1 < orx + orw and rx + rw + 1 > orx and
                        ry - 1 < ory + orh and ry + rh + 1 > ory):
                    overlap = True
                    break
            if not overlap:
                break
        else:
            continue  # couldn't place this room

        rooms.append((rx, ry, rw, rh))

        # Draw room: walls on edges, fill inside
        for dy in range(rh):
            for dx in range(rw):
                y, x = ry + dy, rx + dx
                if 0 < y < H - 1 and 0 < x < W - 1:
                    if dy == 0 or dy == rh - 1 or dx == 0 or dx == rw - 1:
                        grid[y][x] = "WALL"
                    else:
                        grid[y][x] = fill

    return rooms


def _add_doors(grid: list, rooms: list[tuple[int, int, int, int]]):
    """Punch 2-3 door openings per room on different sides."""
    W, H = MAP_WIDTH, MAP_HEIGHT

    for rx, ry, rw, rh in rooms:
        sides = random.sample(["top", "bottom", "left", "right"],
                              k=min(random.randint(2, 3), 4))
        for side in sides:
            if side == "top" and ry > 1:
                dx = rx + random.randint(1, max(1, rw - 2))
                if 0 < dx < W - 1:
                    grid[ry][dx] = "DOOR"
                    # Clear the tile outside the door too
                    if ry - 1 > 0 and grid[ry - 1][dx] == "WALL":
                        grid[ry - 1][dx] = "GRASS"
            elif side == "bottom" and ry + rh - 1 < H - 1:
                dx = rx + random.randint(1, max(1, rw - 2))
                if 0 < dx < W - 1:
                    grid[ry + rh - 1][dx] = "DOOR"
                    if ry + rh < H - 1 and grid[ry + rh][dx] == "WALL":
                        grid[ry + rh][dx] = "GRASS"
            elif side == "left" and rx > 1:
                dy = ry + random.randint(1, max(1, rh - 2))
                if 0 < dy < H - 1:
                    grid[dy][rx] = "DOOR"
                    if rx - 1 > 0 and grid[dy][rx - 1] == "WALL":
                        grid[dy][rx - 1] = "GRASS"
            elif side == "right" and rx + rw - 1 < W - 1:
                dy = ry + random.randint(1, max(1, rh - 2))
                if 0 < dy < H - 1:
                    grid[dy][rx + rw - 1] = "DOOR"
                    if rx + rw < W - 1 and grid[dy][rx + rw] == "WALL":
                        grid[dy][rx + rw] = "GRASS"


def _scatter_water(grid: list, theme: str):
    """Add water decoration tiles."""
    W, H = MAP_WIDTH, MAP_HEIGHT
    count = random.randint(3, 8)
    if theme in ("forest", "swamp", "jungle"):
        count = random.randint(6, 12)
    for _ in range(count):
        x, y = random.randint(1, W - 2), random.randint(1, H - 2)
        if grid[y][x] == "GRASS":
            grid[y][x] = "WATER"


# ── Connectivity verification & repair ────────────────────

def _flood_fill(grid: list, start: tuple[int, int]) -> set[tuple[int, int]]:
    """BFS flood fill from start. Returns set of all reachable walkable tiles."""
    H = len(grid)
    W = len(grid[0]) if H > 0 else 0
    sx, sy = start

    if not (0 <= sx < W and 0 <= sy < H) or grid[sy][sx] == "WALL":
        return set()

    visited = set()
    queue = deque([(sx, sy)])
    visited.add((sx, sy))

    while queue:
        x, y = queue.popleft()
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nx, ny = x + dx, y + dy
            if (0 <= nx < W and 0 <= ny < H and
                    (nx, ny) not in visited and grid[ny][nx] != "WALL"):
                visited.add((nx, ny))
                queue.append((nx, ny))

    return visited


def _find_all_regions(grid: list) -> list[set[tuple[int, int]]]:
    """Find all disconnected walkable regions."""
    H = len(grid)
    W = len(grid[0]) if H > 0 else 0
    visited = set()
    regions = []

    for y in range(H):
        for x in range(W):
            if grid[y][x] != "WALL" and (x, y) not in visited:
                region = _flood_fill(grid, (x, y))
                visited |= region
                regions.append(region)

    return regions


def _ensure_connectivity(grid: list, player_start: tuple[int, int]) -> list:
    """
    Verify all walkable tiles are reachable from player_start.
    If not, carve corridors between disconnected regions until
    the entire map is connected.
    """
    regions = _find_all_regions(grid)
    if len(regions) <= 1:
        return grid

    # Find the region containing the player start
    main_region = None
    for region in regions:
        if player_start in region:
            main_region = region
            break

    if main_region is None:
        # Player start itself is on WALL — clear it and re-check
        px, py = player_start
        grid[py][px] = "GRASS"
        return _ensure_connectivity(grid, player_start)

    # Connect each disconnected region to the main region
    other_regions = [r for r in regions if r is not main_region]
    for other in other_regions:
        _carve_corridor(grid, main_region, other)
        # After carving, merge: re-flood from player start to update main region
        main_region = _flood_fill(grid, player_start)

    return grid


def _carve_corridor(grid: list, region_a: set, region_b: set):
    """
    Carve a straight-line corridor (L-shaped) between the closest
    pair of tiles in region_a and region_b.
    """
    H = len(grid)
    W = len(grid[0]) if H > 0 else 0

    # Find closest pair between regions
    best_dist = float("inf")
    best_a = best_b = None

    # Sample up to 50 tiles from each to keep it fast
    sample_a = random.sample(sorted(region_a), min(50, len(region_a)))
    sample_b = random.sample(sorted(region_b), min(50, len(region_b)))

    for ax, ay in sample_a:
        for bx, by in sample_b:
            dist = abs(ax - bx) + abs(ay - by)
            if dist < best_dist:
                best_dist = dist
                best_a = (ax, ay)
                best_b = (bx, by)

    if best_a is None or best_b is None:
        return

    ax, ay = best_a
    bx, by = best_b

    # Carve L-shaped corridor: horizontal first, then vertical
    x, y = ax, ay
    while x != bx:
        x += 1 if bx > x else -1
        if 0 < x < W - 1 and 0 < y < H - 1:
            if grid[y][x] == "WALL":
                grid[y][x] = "DOOR"

    while y != by:
        y += 1 if by > y else -1
        if 0 < x < W - 1 and 0 < y < H - 1:
            if grid[y][x] == "WALL":
                grid[y][x] = "DOOR"


# ── Entity placement ─────────────────────────────────────

def _pick_positions(
    reachable: set[tuple[int, int]],
    used: set[tuple[int, int]],
    count: int,
) -> list[tuple[int, int]]:
    """Pick `count` random positions from reachable tiles, avoiding `used`."""
    available = list(reachable - used)
    random.shuffle(available)
    chosen = available[:count]
    used.update(chosen)
    return chosen
