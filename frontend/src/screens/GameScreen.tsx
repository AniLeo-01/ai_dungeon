import { useState, useEffect, useCallback, useRef } from "react";
import type { GameData } from "../api/client";
import {
  movePlayer,
  attackEnemy,
  usePotion,
  useItem,
  unequipItem,
  getNpcDialogue,
  advanceChapter,
} from "../api/client";

// ── Sprite & tile data ───────────────────────────────

const SPRITES = {
  hero: {
    warrior: [
      "00111100",
      "01111110",
      "00111100",
      "01011010",
      "11111111",
      "01011010",
      "01000010",
      "01100110",
    ],
    mage: [
      "00111100",
      "01111110",
      "00111100",
      "01111010",
      "11101111",
      "01111010",
      "01100010",
      "01100110",
    ],
    rogue: [
      "00111100",
      "01111110",
      "00111100",
      "01111010",
      "01111110",
      "00111100",
      "01000010",
      "11100111",
    ],
  },
  enemies: {
    goblin: [
      "00111100",
      "01011010",
      "00111100",
      "01111110",
      "11011011",
      "00111100",
      "01100110",
      "01100110",
    ],
    dragon: [
      "01000010",
      "11111111",
      "01111110",
      "11111111",
      "01111110",
      "11111111",
      "01000010",
      "10100101",
    ],
    skeleton: [
      "00111100",
      "01111110",
      "00111100",
      "01111110",
      "01111110",
      "01100110",
      "01100110",
      "01100110",
    ],
    boss: [
      "01111110",
      "11111111",
      "11011011",
      "11111111",
      "01111110",
      "11111111",
      "10100101",
      "11000011",
    ],
  },
  npc: [
    "00111100",
    "01111110",
    "00111100",
    "01011010",
    "01111110",
    "00111100",
    "01000010",
    "01100110",
  ],
} as const;

const TILE_BG: Record<string, string> = {
  GRASS: "#14532d",
  WALL: "#44403c",
  WATER: "#1e3a5f",
  DUNGEON: "#1c1917",
  DOOR: "#92400e",
  CHEST: "#1c1917",
};
const TILE_CHAR: Record<string, string> = {
  GRASS: "·",
  WALL: "█",
  WATER: "≈",
  DUNGEON: "▓",
  DOOR: "◻",
  CHEST: "◈",
};
const TILE_COLOR: Record<string, string> = {
  CHEST: "#fbbf24",
  DOOR: "#d97706",
  WATER: "#60a5fa",
};
const CLASS_COLOR: Record<string, string> = {
  warrior: "#4ade80",
  mage: "#a855f7",
  rogue: "#fbbf24",
};

const ITEM_COLOR: Record<string, string> = {
  weapon: "#ef4444",
  armor: "#60a5fa",
  consumable: "#4ade80",
  accessory: "#fbbf24",
};
const ITEM_ICON: Record<string, string> = {
  weapon: "⚔",
  armor: "🛡",
  consumable: "💊",
  accessory: "💎",
};
const SLOT_ICON: Record<string, string> = {
  weapon: "⚔",
  armor: "🛡",
  accessory: "💎",
};

const CELL = 30;
const VISION_RADIUS = 3;

const DPAD: ([number, number, string] | null)[] = [
  null,
  [0, -1, "▲"],
  null,
  [-1, 0, "◀"],
  null,
  [1, 0, "▶"],
  null,
  [0, 1, "▼"],
  null,
];

const MOVES: Record<string, [number, number]> = {
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  w: [0, -1],
  s: [0, 1],
  a: [-1, 0],
  d: [1, 0],
};

// ── Main component ───────────────────────────────────

interface Props {
  sessionId: string;
  initialData: GameData;
}

export default function GameScreen({ sessionId, initialData }: Props) {
  const [game, setGame] = useState<GameData>(initialData);
  const [combat, setCombat] = useState<{
    enemy: GameData["enemies"][0];
  } | null>(null);
  const [combatLog, setCombatLog] = useState<string[]>([]);
  const [dialogue, setDialogue] = useState<{
    npc: GameData["npcs"][0];
    text: string;
  } | null>(null);
  const [scene, setScene] = useState<string | null>(
    initialData.intro || initialData.story?.intro || null,
  );
  const [toast, setToast] = useState("");
  const [aiTyping, setAiTyping] = useState(false);
  const [combatBusy, setCombatBusy] = useState(false);
  const [chapterDone, setChapterDone] = useState<{ nextTitle: string } | null>(
    null,
  );
  const [victory, setVictory] = useState<string | null>(null);
  const [advancing, setAdvancing] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animRef = useRef<number>(0);
  const tickRef = useRef(0);
  const revealedRef = useRef<Set<string>>(new Set());

  const hero = game.heroStats;
  const heroColor = CLASS_COLOR[hero.class] || "#4ade80";
  const chapter = game.story?.chapters?.[hero.chapter];

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(""), 3000);
  }, []);

  const clearCombat = () => {
    setCombat(null);
    setCombatLog([]);
    setCombatBusy(false);
  };

  // ── Canvas render ──────────────────────────────────

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d")!;

    const draw = () => {
      tickRef.current++;
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      const px = game.playerPos.x;
      const py = game.playerPos.y;

      // Mark tiles within vision as permanently revealed
      for (let dy = -VISION_RADIUS; dy <= VISION_RADIUS; dy++) {
        for (let dx = -VISION_RADIUS; dx <= VISION_RADIUS; dx++) {
          if (dx * dx + dy * dy <= VISION_RADIUS * VISION_RADIUS) {
            revealedRef.current.add(`${px + dx},${py + dy}`);
          }
        }
      }

      const isVisible = (x: number, y: number) => {
        const ddx = x - px,
          ddy = y - py;
        return ddx * ddx + ddy * ddy <= VISION_RADIUS * VISION_RADIUS;
      };
      const isRevealed = (x: number, y: number) =>
        revealedRef.current.has(`${x},${y}`);

      // Tiles
      game.map.forEach((row, y) => {
        row.forEach((tile, x) => {
          const tx = x * CELL;
          const ty = y * CELL;
          const vis = isVisible(x, y);
          const rev = isRevealed(x, y);

          if (!rev) {
            // Unexplored: pitch black
            ctx.fillStyle = "#000";
            ctx.fillRect(tx, ty, CELL, CELL);
            return;
          }

          ctx.fillStyle = TILE_BG[tile] || "#14532d";
          ctx.fillRect(tx, ty, CELL, CELL);
          // Grid lines
          ctx.fillStyle = "#ffffff08";
          ctx.fillRect(tx, ty, CELL, 1);
          ctx.fillRect(tx, ty, 1, CELL);
          // Tile glyph
          if (tile !== "GRASS") {
            ctx.fillStyle = TILE_COLOR[tile] || "#6b7280";
            ctx.font = `${CELL * 0.55}px Courier New`;
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(TILE_CHAR[tile] || "", tx + CELL / 2, ty + CELL / 2);
          }

          // Fog over revealed-but-not-visible tiles
          if (!vis) {
            ctx.fillStyle = "rgba(0,0,0,0.6)";
            ctx.fillRect(tx, ty, CELL, CELL);
          }
        });
      });

      // Opened chests (only in revealed areas)
      for (const c of game.chests) {
        if (c.opened && isRevealed(c.x, c.y)) {
          ctx.fillStyle = "#44403c";
          ctx.fillRect(c.x * CELL + 4, c.y * CELL + 4, CELL - 8, CELL - 8);
        }
      }

      // NPCs (only if visible)
      for (const n of game.npcs) {
        if (!isVisible(n.x, n.y)) continue;
        ctx.fillStyle = "#1e3a5f";
        ctx.fillRect(n.x * CELL + 2, n.y * CELL + 2, CELL - 4, CELL - 4);
        drawSprite(
          ctx,
          SPRITES.npc,
          "#60a5fa",
          n.x * CELL + 3,
          n.y * CELL + 3,
          3,
        );
      }

      // Enemies (only if visible)
      const bob = Math.sin(tickRef.current * 0.08) * 2;
      for (const e of game.enemies) {
        if (!e.alive || !isVisible(e.x, e.y)) continue;
        const spr =
          SPRITES.enemies[e.sprite as keyof typeof SPRITES.enemies] ||
          SPRITES.enemies.goblin;
        drawSprite(
          ctx,
          spr,
          "#ef4444",
          e.x * CELL + 3,
          e.y * CELL + 3 + (e.isBoss ? 0 : bob),
          3,
        );
        // HP bar
        const pct = e.currentHp / e.hp;
        ctx.fillStyle = "#200";
        ctx.fillRect(e.x * CELL + 2, e.y * CELL + CELL - 5, CELL - 4, 3);
        ctx.fillStyle = pct > 0.5 ? "#4ade80" : "#ef4444";
        ctx.fillRect(
          e.x * CELL + 2,
          e.y * CELL + CELL - 5,
          (CELL - 4) * pct,
          3,
        );
      }

      // Player
      const heroSprite =
        SPRITES.hero[hero.class as keyof typeof SPRITES.hero] ||
        SPRITES.hero.warrior;
      const playerBob = Math.sin(tickRef.current * 0.1) * 2;
      drawSprite(
        ctx,
        heroSprite,
        heroColor,
        px * CELL + 3,
        py * CELL + 3 + playerBob,
        3,
      );

      animRef.current = requestAnimationFrame(draw);
    };

    animRef.current = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(animRef.current);
  }, [game, hero, heroColor]);

  // ── Keyboard ───────────────────────────────────────

  useEffect(() => {
    const handler = async (e: KeyboardEvent) => {
      if (victory || chapterDone) return;
      if (scene) {
        setScene(null);
        return;
      }
      if (combat || dialogue || combatBusy) return;
      const delta = MOVES[e.key];
      if (!delta) return;
      e.preventDefault();
      await doMove(delta[0], delta[1]);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [scene, combat, dialogue, combatBusy, game, victory, chapterDone]);

  // ── Actions ────────────────────────────────────────

  const doMove = async (dx: number, dy: number) => {
    const res = await movePlayer(sessionId, dx, dy);
    if (!res.ok) return;

    switch (res.event) {
      case "move":
        setGame((g) => ({ ...g, playerPos: res.playerPos }));
        if (res.msg) showToast(res.msg);
        break;
      case "combat":
        setCombatLog([
          `⚔️ ${res.enemy.name} appears!`,
          `"${res.enemy.taunt || "Prepare to die!"}"`,
        ]);
        setCombat({ enemy: res.enemy });
        break;
      case "dialogue":
        openDialogue(res.npc);
        break;
      case "chest": {
        setGame((g) => ({
          ...g,
          heroStats: res.hero,
          chests: res.chests,
          playerPos: res.playerPos,
        }));
        const lootName =
          typeof res.loot === "string"
            ? res.loot
            : res.loot?.name || "treasure";
        showToast(`📦 Found: ${lootName} + 25 Gold!`);
        break;
      }
    }
  };

  const doAttack = async (abilityIndex = -1) => {
    if (!combat || combatBusy) return;
    setCombatBusy(true);
    const res = await attackEnemy(sessionId, combat.enemy.id, abilityIndex);
    if (res.log) setCombatLog((prev) => [...prev, ...res.log]);
    setGame((g) => ({ ...g, heroStats: res.hero, enemies: res.enemies }));

    switch (res.outcome) {
      case "game_complete":
        setTimeout(() => {
          clearCombat();
          const msg = res.log
            ?.find((l: string) => l.includes("🏆"))
            ?.replace("🏆 ", "");
          setVictory(msg || "You have conquered the darkness!");
        }, 1500);
        break;
      case "chapter_complete": {
        const chapters = game.story?.chapters || [];
        const nextCh = hero.chapter + 1;
        const nextTitle = chapters[nextCh]?.title || `Chapter ${nextCh + 1}`;
        setTimeout(() => {
          clearCombat();
          setChapterDone({ nextTitle });
        }, 1500);
        break;
      }
      case "victory":
        setTimeout(clearCombat, 1500);
        break;
      case "defeat":
        setGame((g) => ({ ...g, playerPos: res.playerPos }));
        setTimeout(clearCombat, 2000);
        break;
      default:
        setCombat((prev) => (prev ? { ...prev, enemy: res.enemy } : null));
        setCombatBusy(false);
    }
  };

  const doPotion = async () => {
    if (!combat || combatBusy) return;
    setCombatBusy(true);
    const res = await usePotion(sessionId, combat.enemy.id);
    if (!res.ok) {
      showToast("No potions!");
      setCombatBusy(false);
      return;
    }
    if (res.log) setCombatLog((prev) => [...prev, ...res.log]);
    setGame((g) => ({ ...g, heroStats: res.hero }));
    if (res.outcome === "defeat") {
      setGame((g) => ({ ...g, playerPos: res.playerPos }));
      setTimeout(clearCombat, 2000);
    } else {
      setCombatBusy(false);
    }
  };

  const doUseItem = async (itemIndex: number) => {
    if (dialogue) return;
    const res = await useItem(sessionId, itemIndex);
    if (!res.ok) {
      showToast(res.msg || "Cannot use that item");
      return;
    }
    setGame((g) => ({ ...g, heroStats: res.hero }));
    showToast(res.msg);
  };

  const doUnequip = async (slot: string) => {
    const res = await unequipItem(sessionId, slot);
    if (!res.ok) {
      showToast(res.msg || "Nothing to unequip");
      return;
    }
    setGame((g) => ({ ...g, heroStats: res.hero }));
    showToast(res.msg);
  };

  const openDialogue = async (npc: GameData["npcs"][0]) => {
    setDialogue({ npc, text: "" });
    setAiTyping(true);
    const res = await getNpcDialogue(sessionId, npc.id);
    setAiTyping(false);
    setDialogue({ npc, text: res.response || npc.greeting });
  };

  const doAdvance = async () => {
    setAdvancing(true);
    try {
      const res = await advanceChapter(sessionId);
      revealedRef.current = new Set();
      setGame((g) => ({
        ...g,
        map: res.map,
        enemies: res.enemies,
        npcs: res.npcs,
        chests: res.chests,
        playerPos: res.playerPos,
        heroStats: res.hero,
      }));
      setChapterDone(null);
      const ch = res.hero.chapter;
      const title = game.story?.chapters?.[ch]?.title || `Chapter ${ch + 1}`;
      const objective =
        game.story?.chapters?.[ch]?.objective || "A new challenge awaits...";
      setScene(`📖 ${title}\n\n${objective}`);
    } catch {
      showToast("Failed to advance chapter");
    }
    setAdvancing(false);
  };

  // ── Derived values ─────────────────────────────────

  const hpPct = (hero.hp / hero.maxHp) * 100;
  const mpPct = (hero.mp / hero.maxMp) * 100;
  const xpPct = (hero.xp / hero.xpToNext) * 100;
  const hpColor =
    hpPct > 50 ? "var(--accent)" : hpPct > 25 ? "var(--gold)" : "var(--red)";

  // ── Render ─────────────────────────────────────────

  return (
    <div
      style={{
        background: "var(--bg)",
        height: "100vh",
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      {/* HUD */}
      <div
        style={{
          background: "var(--panel)",
          borderBottom: "1px solid var(--border)",
          padding: "8px 16px",
          display: "flex",
          alignItems: "center",
          gap: 14,
          flexWrap: "wrap",
        }}
      >
        <div
          style={{
            color: "var(--accent)",
            fontWeight: "bold",
            fontSize: 14,
            minWidth: 130,
          }}
        >
          {hero.name}{" "}
          <span style={{ color: "var(--muted)", fontSize: 11 }}>
            Lv.{hero.level} {hero.class}
          </span>
        </div>
        <Bar
          label="HP"
          pct={hpPct}
          color={hpColor}
          labelColor="var(--red)"
          value={`${hero.hp}/${hero.maxHp}`}
        />
        <Bar
          label="MP"
          pct={mpPct}
          color="var(--blue)"
          labelColor="var(--blue)"
          value={`${hero.mp}/${hero.maxMp}`}
        />
        <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
          <span style={{ color: "var(--gold)", fontSize: 11 }}>XP</span>
          <div
            style={{
              width: 55,
              height: 6,
              background: "#1a1500",
              border: "1px solid #2a2000",
            }}
          >
            <div
              style={{
                height: "100%",
                width: `${xpPct}%`,
                background: "var(--gold)",
                transition: "width .3s",
              }}
            />
          </div>
        </div>
        <div style={{ color: "var(--gold)", fontSize: 12 }}>
          💰 {hero.gold}G
        </div>
        <div
          style={{ color: "var(--muted)", fontSize: 10, marginLeft: "auto" }}
        >
          {game.world?.worldName}
        </div>
      </div>

      {/* Play area */}
      <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
        {/* Canvas + D-pad */}
        <div
          style={{
            flexShrink: 0,
            padding: 12,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
          }}
        >
          <div
            style={{ position: "relative", border: "2px solid var(--border)" }}
          >
            <canvas
              ref={canvasRef}
              width={600}
              height={450}
              style={{ display: "block", imageRendering: "pixelated" }}
            />
            {toast && (
              <div
                style={{
                  position: "absolute",
                  top: 8,
                  left: "50%",
                  transform: "translateX(-50%)",
                  background: "rgba(0,0,0,.92)",
                  border: "1px solid var(--accent)",
                  color: "var(--accent)",
                  padding: "6px 16px",
                  fontSize: 12,
                  whiteSpace: "nowrap",
                  animation: "slideUp .3s ease",
                  zIndex: 5,
                }}
              >
                {toast}
              </div>
            )}
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(3,36px)",
              gridTemplateRows: "repeat(3,36px)",
              gap: 2,
            }}
          >
            {DPAD.map((btn, i) =>
              btn ? (
                <button
                  key={i}
                  className="game-btn"
                  style={{ padding: 0, textAlign: "center", fontSize: 14 }}
                  onClick={() => doMove(btn[0], btn[1])}
                >
                  {btn[2]}
                </button>
              ) : (
                <div key={i} />
              ),
            )}
          </div>
        </div>

        {/* Sidebar */}
        <div
          style={{
            flex: 1,
            padding: 12,
            display: "flex",
            flexDirection: "column",
            gap: 10,
            overflowY: "auto",
            minWidth: 0,
          }}
        >
          <SideCard
            label={`◈ CH.${hero.chapter + 1} — ${chapter?.title || "QUEST"}`}
            accentColor="var(--gold)"
          >
            <div style={{ fontSize: 11, lineHeight: 1.6 }}>
              {chapter?.objective ||
                game.world?.mainQuest ||
                "Explore the world"}
            </div>
            {chapter?.hint && (
              <div
                style={{ fontSize: 10, color: "var(--muted)", marginTop: 4 }}
              >
                💡 {chapter.hint}
              </div>
            )}
          </SideCard>

          <SideCard label="◈ EQUIPMENT" accentColor="#c084fc">
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              {(["weapon", "armor", "accessory"] as const).map((slot) => {
                const eq = hero.equipped?.[slot];
                return (
                  <div
                    key={slot}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      fontSize: 11,
                      padding: "3px 6px",
                      background: "#ffffff06",
                      borderLeft: eq ? "2px solid #c084fc" : "2px solid #333",
                    }}
                  >
                    <span style={{ fontSize: 13 }}>{SLOT_ICON[slot]}</span>
                    <span
                      style={{
                        color: "var(--muted)",
                        textTransform: "uppercase",
                        fontSize: 9,
                        minWidth: 55,
                      }}
                    >
                      {slot}
                    </span>
                    {eq ? (
                      <>
                        <span style={{ color: "#c084fc", flex: 1 }}>
                          {eq.name}
                        </span>
                        <StatBadges attack={eq.attack} defense={eq.defense} />
                        <span
                          onClick={() => doUnequip(slot)}
                          style={{
                            color: "var(--red)",
                            fontSize: 9,
                            cursor: "pointer",
                            marginLeft: 4,
                          }}
                        >
                          [X]
                        </span>
                      </>
                    ) : (
                      <span
                        style={{ color: "#444", fontStyle: "italic", flex: 1 }}
                      >
                        empty
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </SideCard>

          <SideCard
            label={`◈ INVENTORY (${hero.inventory.length})`}
            accentColor="var(--accent)"
          >
            <div
              style={{
                maxHeight: 150,
                overflowY: "auto",
                display: "flex",
                flexDirection: "column",
                gap: 2,
              }}
            >
              {hero.inventory.length === 0 && (
                <div
                  style={{ fontSize: 10, color: "#444", fontStyle: "italic" }}
                >
                  Empty — find loot in chests!
                </div>
              )}
              {hero.inventory.map((rawItem, i) => {
                const item =
                  typeof rawItem === "string"
                    ? { name: rawItem, type: "accessory" as string }
                    : rawItem;
                const col = ITEM_COLOR[item.type] || "#888";
                const action =
                  item.type === "consumable"
                    ? "USE"
                    : ["weapon", "armor", "accessory"].includes(item.type)
                      ? "EQUIP"
                      : "";
                return (
                  <div
                    key={i}
                    onClick={() => doUseItem(i)}
                    title={item.description || item.name}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      fontSize: 11,
                      padding: "3px 6px",
                      cursor: "pointer",
                      background: "#ffffff06",
                      borderLeft: `2px solid ${col}`,
                      transition: "background .15s",
                    }}
                    onMouseEnter={(e) =>
                      (e.currentTarget.style.background = "#ffffff15")
                    }
                    onMouseLeave={(e) =>
                      (e.currentTarget.style.background = "#ffffff06")
                    }
                  >
                    <span style={{ fontSize: 12 }}>
                      {ITEM_ICON[item.type] || "◆"}
                    </span>
                    <span style={{ color: col, flex: 1 }}>{item.name}</span>
                    <StatBadges
                      attack={item.attack}
                      defense={item.defense}
                      heal={item.heal}
                      mana={item.mana}
                    />
                    {action && (
                      <span
                        style={{
                          color: col,
                          fontSize: 9,
                          fontWeight: "bold",
                          marginLeft: 2,
                        }}
                      >
                        [{action}]
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </SideCard>

          {hero.abilities.length > 0 && (
            <SideCard label="◈ ABILITIES" accentColor="var(--purple)">
              {hero.abilities.map((ab, i) => (
                <div
                  key={i}
                  style={{ fontSize: 11, color: "#c084fc", marginBottom: 3 }}
                >
                  ✨ {ab.name}{" "}
                  <span style={{ color: "var(--muted)" }}>({ab.cost}MP)</span>
                </div>
              ))}
            </SideCard>
          )}

          <SideCard label="CONTROLS" accentColor="var(--border)">
            <div
              style={{ fontSize: 10, color: "var(--muted)", lineHeight: 1.9 }}
            >
              WASD / Arrows — Move
              <br />
              Walk into <span style={{ color: "var(--red)" }}>enemies</span> to
              fight
              <br />
              Walk into <span style={{ color: "var(--blue)" }}>NPCs</span> to
              talk
              <br />
              Walk into <span style={{ color: "var(--gold)" }}>chests</span> to
              open
              <br />
              Click <span style={{ color: "var(--accent)" }}>items</span> to
              use/equip
            </div>
          </SideCard>
        </div>
      </div>

      {/* Scene intro */}
      {scene && (
        <Overlay>
          <div
            style={{
              color: "var(--accent)",
              fontSize: 10,
              letterSpacing: 4,
              marginBottom: 16,
            }}
          >
            ◈ BEGINNING ◈
          </div>
          <div
            style={{
              fontSize: 14,
              lineHeight: 1.9,
              marginBottom: 24,
              whiteSpace: "pre-line",
            }}
          >
            {scene}
          </div>
          <button className="rpg-btn" onClick={() => setScene(null)}>
            ▶ BEGIN ADVENTURE
          </button>
          <div style={{ color: "var(--muted)", fontSize: 10, marginTop: 10 }}>
            Press any key to continue
          </div>
        </Overlay>
      )}

      {/* Combat */}
      {combat && (
        <Overlay bg="rgba(0,0,0,.96)" borderColor="var(--red)">
          <div
            style={{
              color: "var(--red)",
              textAlign: "center",
              fontSize: 11,
              letterSpacing: 4,
              marginBottom: 16,
            }}
          >
            ◈ BATTLE ◈
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 16,
            }}
          >
            <Combatant
              label={hero.name}
              color={heroColor}
              sprite={
                SPRITES.hero[hero.class as keyof typeof SPRITES.hero] ||
                SPRITES.hero.warrior
              }
              hpPct={hpPct}
              hp={hero.hp}
            />
            <div
              style={{
                color: "var(--red)",
                fontSize: 22,
                animation: "blink 1s infinite",
              }}
            >
              ⚔
            </div>
            <Combatant
              label={combat.enemy.name}
              color="var(--red)"
              sprite={
                SPRITES.enemies[
                  combat.enemy.sprite as keyof typeof SPRITES.enemies
                ] || SPRITES.enemies.goblin
              }
              hpPct={(combat.enemy.currentHp / combat.enemy.hp) * 100}
              hp={combat.enemy.currentHp}
              isBoss={combat.enemy.isBoss}
            />
          </div>
          <CombatLog lines={combatLog} heroName={hero.name} />
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              className="combat-btn"
              onClick={() => doAttack()}
              disabled={combatBusy}
            >
              ⚔ ATTACK
            </button>
            {hero.abilities.map((ab, i) => (
              <button
                key={i}
                className="ab-btn"
                onClick={() => doAttack(i)}
                disabled={combatBusy || hero.mp < ab.cost}
              >
                ✨ {ab.name} ({ab.cost}MP)
              </button>
            ))}
            <button
              className="game-btn"
              onClick={doPotion}
              disabled={combatBusy}
            >
              💊 POTION
            </button>
          </div>
          <div
            style={{
              color: "var(--muted)",
              fontSize: 10,
              marginTop: 10,
              textAlign: "center",
            }}
          >
            {combatBusy ? "⏳ Processing…" : "◈ YOUR TURN ◈"}
          </div>
        </Overlay>
      )}

      {/* Dialogue */}
      {dialogue && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,.88)",
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "center",
            zIndex: 100,
            padding: 20,
          }}
        >
          <div
            style={{
              background: "#0a0a14",
              border: "2px solid var(--blue)",
              padding: 20,
              maxWidth: 520,
              width: "100%",
              animation: "slideUp .3s ease",
              marginBottom: 20,
            }}
          >
            <div style={{ display: "flex", gap: 14, alignItems: "flex-start" }}>
              <div style={{ textAlign: "center", flexShrink: 0 }}>
                <div style={{ fontSize: 32 }}>☺</div>
                <div style={{ color: "var(--blue)", fontSize: 11 }}>
                  {dialogue.npc.name}
                </div>
                <div style={{ color: "var(--muted)", fontSize: 9 }}>
                  {dialogue.npc.role}
                </div>
              </div>
              <div
                style={{
                  flex: 1,
                  fontSize: 13,
                  lineHeight: 1.8,
                  minHeight: 60,
                }}
              >
                {aiTyping ? (
                  <span
                    style={{
                      color: "var(--muted)",
                      animation: "blink .5s infinite",
                    }}
                  >
                    ▌ Thinking…
                  </span>
                ) : (
                  dialogue.text || dialogue.npc.greeting
                )}
              </div>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "flex-end",
                marginTop: 12,
              }}
            >
              <button
                className="game-btn"
                style={{ borderColor: "var(--blue)", color: "var(--blue)" }}
                onClick={() => setDialogue(null)}
              >
                ✗ FAREWELL
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Chapter complete */}
      {chapterDone && (
        <Overlay borderColor="var(--gold)">
          <div style={{ textAlign: "center" }}>
            <div
              style={{
                color: "var(--gold)",
                fontSize: 11,
                letterSpacing: 4,
                marginBottom: 12,
              }}
            >
              ◈ CHAPTER COMPLETE ◈
            </div>
            <div
              style={{ fontSize: 18, color: "var(--accent)", marginBottom: 8 }}
            >
              {chapter?.title || "Chapter Complete"}
            </div>
            <div
              style={{
                fontSize: 12,
                color: "var(--muted)",
                marginBottom: 20,
                lineHeight: 1.7,
              }}
            >
              The path ahead grows darker. Prepare for the next challenge.
            </div>
            <div
              style={{ fontSize: 14, color: "var(--gold)", marginBottom: 20 }}
            >
              Next: {chapterDone.nextTitle}
            </div>
            <button
              className="rpg-btn"
              onClick={doAdvance}
              disabled={advancing}
              style={{ minWidth: 180 }}
            >
              {advancing ? "⏳ Loading new area..." : "▶ CONTINUE QUEST"}
            </button>
          </div>
        </Overlay>
      )}

      {/* Victory */}
      {victory && (
        <Overlay borderColor="var(--gold)">
          <div style={{ textAlign: "center" }}>
            <div
              style={{
                color: "var(--gold)",
                fontSize: 13,
                letterSpacing: 6,
                marginBottom: 16,
                animation: "blink 1.5s infinite",
              }}
            >
              ◈ VICTORY ◈
            </div>
            <div
              style={{ fontSize: 28, color: "var(--gold)", marginBottom: 12 }}
            >
              {hero.name} Triumphant!
            </div>
            <div
              style={{
                fontSize: 13,
                color: "var(--text)",
                lineHeight: 1.9,
                maxWidth: 400,
                margin: "0 auto 24px",
              }}
            >
              {victory}
            </div>
            <div
              style={{
                display: "flex",
                gap: 8,
                justifyContent: "center",
                flexWrap: "wrap",
                marginBottom: 12,
              }}
            >
              <Pill color="var(--accent)">Lv.{hero.level}</Pill>
              <Pill color="var(--gold)">{hero.gold}G</Pill>
              <Pill color="var(--muted)">
                {game.story?.chapters?.length || 0} Chapters
              </Pill>
            </div>
            <button
              className="rpg-btn"
              onClick={() => window.location.reload()}
              style={{ minWidth: 180 }}
            >
              ▶ PLAY AGAIN
            </button>
          </div>
        </Overlay>
      )}
    </div>
  );
}

// ── Helpers ──────────────────────────────────────────

function drawSprite(
  ctx: CanvasRenderingContext2D,
  pattern: readonly string[],
  color: string,
  ox: number,
  oy: number,
  px: number,
) {
  ctx.fillStyle = color;
  for (let y = 0; y < pattern.length; y++)
    for (let x = 0; x < pattern[y].length; x++)
      if (pattern[y][x] === "1") ctx.fillRect(ox + x * px, oy + y * px, px, px);
}

function logColor(line: string, heroName: string): string {
  if (line.includes("attacks") && !line.includes(heroName)) return "var(--red)";
  if (line.includes(heroName)) return "var(--accent)";
  return "var(--gold)";
}

// ── Sub-components ───────────────────────────────────

function Bar({
  label,
  pct,
  color,
  labelColor,
  value,
}: {
  label: string;
  pct: number;
  color: string;
  labelColor: string;
  value: string;
}) {
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 5,
        flex: 1,
        minWidth: 130,
      }}
    >
      <span style={{ color: labelColor, fontSize: 11, minWidth: 20 }}>
        {label}
      </span>
      <div
        style={{
          flex: 1,
          height: 8,
          background: "#0d0d0d",
          border: "1px solid #222",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${Math.max(0, pct)}%`,
            background: color,
            transition: "width .3s",
          }}
        />
      </div>
      <span style={{ color: "var(--text)", fontSize: 10, minWidth: 55 }}>
        {value}
      </span>
    </div>
  );
}

function SideCard({
  label,
  accentColor,
  children,
}: {
  label: string;
  accentColor: string;
  children: React.ReactNode;
}) {
  return (
    <div
      style={{
        background: "var(--panel)",
        borderLeft: `2px solid ${accentColor}`,
        padding: 10,
      }}
    >
      <div
        style={{
          color: accentColor,
          fontSize: 10,
          letterSpacing: 2,
          marginBottom: 8,
        }}
      >
        {label}
      </div>
      {children}
    </div>
  );
}

function Overlay({
  children,
  bg = "rgba(0,0,0,.93)",
  borderColor = "var(--accent)",
}: {
  children: React.ReactNode;
  bg?: string;
  borderColor?: string;
}) {
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: bg,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 100,
        padding: 20,
      }}
    >
      <div
        style={{
          background: "var(--panel)",
          border: `2px solid ${borderColor}`,
          padding: 28,
          maxWidth: 520,
          width: "100%",
          animation: "slideUp .4s ease",
        }}
      >
        {children}
      </div>
    </div>
  );
}

function Combatant({
  label,
  color,
  sprite,
  hpPct,
  hp,
  isBoss,
}: {
  label: string;
  color: string;
  sprite: readonly string[];
  hpPct: number;
  hp: number;
  isBoss?: boolean;
}) {
  return (
    <div style={{ textAlign: "center" }}>
      <div
        style={{
          animation: "idleAnim 1s steps(2) infinite",
          display: "inline-block",
        }}
      >
        {sprite.map((row, y) => (
          <div key={y} style={{ display: "flex" }}>
            {row.split("").map((px, x) => (
              <div
                key={x}
                style={{
                  width: 6,
                  height: 6,
                  backgroundColor: px === "1" ? color : "transparent",
                }}
              />
            ))}
          </div>
        ))}
      </div>
      <div style={{ color, fontSize: 12, marginTop: 5 }}>{label}</div>
      {isBoss && (
        <div
          style={{
            color: "var(--gold)",
            fontSize: 9,
            animation: "blink 1.5s infinite",
          }}
        >
          ◈ BOSS ◈
        </div>
      )}
      <div
        style={{ display: "flex", alignItems: "center", gap: 4, marginTop: 3 }}
      >
        <div
          style={{
            width: 80,
            height: 5,
            background: "#200",
            border: "1px solid #400",
          }}
        >
          <div
            style={{
              height: "100%",
              width: `${Math.max(0, hpPct)}%`,
              background: color,
              transition: "width .3s",
            }}
          />
        </div>
        <span style={{ fontSize: 10, color: "var(--muted)" }}>{hp}</span>
      </div>
    </div>
  );
}

function CombatLog({ lines, heroName }: { lines: string[]; heroName: string }) {
  return (
    <div
      style={{
        background: "#050505",
        border: "1px solid #1a0000",
        padding: 10,
        height: 90,
        overflowY: "auto",
        marginBottom: 14,
        fontSize: 11,
      }}
    >
      {lines.map((line, i) => (
        <div
          key={i}
          style={{ marginBottom: 2, color: logColor(line, heroName) }}
        >
          {line}
        </div>
      ))}
    </div>
  );
}

function StatBadges({
  attack,
  defense,
  heal,
  mana,
}: {
  attack?: number;
  defense?: number;
  heal?: number;
  mana?: number;
}) {
  return (
    <>
      {attack ? (
        <span style={{ color: "var(--muted)", fontSize: 9 }}>+{attack}ATK</span>
      ) : null}
      {defense ? (
        <span style={{ color: "var(--muted)", fontSize: 9 }}>
          +{defense}DEF
        </span>
      ) : null}
      {heal ? (
        <span style={{ color: "var(--muted)", fontSize: 9 }}>+{heal}HP</span>
      ) : null}
      {mana ? (
        <span style={{ color: "var(--muted)", fontSize: 9 }}>+{mana}MP</span>
      ) : null}
    </>
  );
}

function Pill({
  color,
  children,
}: {
  color: string;
  children: React.ReactNode;
}) {
  return (
    <div
      style={{
        background: "#ffffff08",
        padding: "6px 14px",
        fontSize: 11,
        color,
      }}
    >
      {children}
    </div>
  );
}
