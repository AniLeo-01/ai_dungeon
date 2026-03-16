/** Typed API client for the DungeonForge FastAPI backend. */

const BASE = '/api';

export interface CustomHeroStats {
  attack:  number;
  defense: number;
  hp:      number;
  mp:      number;
}

export interface BuildRequest {
  rpgType:     string;
  storyboard:  string;
  heroName:    string;
  heroClass:   string;
  customStats?: CustomHeroStats;
}

export async function generateHeroClass(rpgType: string): Promise<{
  className: string;
  color: string;
  attack: number;
  defense: number;
  hp: number;
  mp: number;
  label: string;
}> {
  const r = await fetch(`${BASE}/hero/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rpgType }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export interface BuildSession {
  id:     string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  config: BuildRequest;
}

export interface GameData {
  world: {
    worldName:  string;
    mainQuest:  string;
    lore:       string;
    theme:      string;
    locations:  string[];
    faction:    string;
  };
  story: {
    intro:    string;
    chapters: Array<{ title: string; objective: string; hint: string }>;
    victory:  string;
  };
  heroStats: {
    name:      string;
    class:     string;
    hp:        number;
    maxHp:     number;
    mp:        number;
    maxMp:     number;
    attack:    number;
    defense:   number;
    level:     number;
    xp:        number;
    xpToNext:  number;
    gold:      number;
    inventory: Array<{ name: string; type: string; attack?: number; defense?: number; heal?: number; mana?: number; description?: string } | string>;
    equipped:  { weapon: { name: string; attack?: number; defense?: number } | null;
                 armor: { name: string; attack?: number; defense?: number } | null;
                 accessory: { name: string; attack?: number; defense?: number } | null };
    abilities: Array<{ name: string; cost: number; damage: number; description: string }>;
    chapter:   number;
  };
  enemies: Array<{
    id:        number;
    name:      string;
    sprite:    string;
    hp:        number;
    attack:    number;
    defense:   number;
    xp:        number;
    loot:      string;
    taunt:     string;
    isBoss?:   boolean;
    x:         number;
    y:         number;
    currentHp: number;
    alive:     boolean;
  }>;
  npcs: Array<{
    id:       number;
    name:     string;
    role:     string;
    greeting: string;
    tip:      string;
    x:        number;
    y:        number;
  }>;
  chests: Array<{ x: number; y: number; opened: boolean; loot: { name: string; type: string } | string }>;
  map:        string[][];
  playerPos:  { x: number; y: number };
  intro?:     string;
}

// ── Build ─────────────────────────────────────────────

export async function startBuild(req: BuildRequest): Promise<BuildSession> {
  const r = await fetch(`${BASE}/build`, {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify(req),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export function streamBuild(
  sessionId: string,
  onEvent:  (e: { step: string; message: string; level: string; progress: number; done?: boolean }) => void,
): EventSource {
  const es = new EventSource(`${BASE}/build/${sessionId}/stream`);
  es.onmessage = (ev) => {
    try { onEvent(JSON.parse(ev.data)); } catch { /* ignore */ }
  };
  return es;
}

export async function getGame(sessionId: string): Promise<GameData> {
  const r = await fetch(`${BASE}/game/${sessionId}`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function getAssets(sessionId: string) {
  const r = await fetch(`${BASE}/build/${sessionId}/assets`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

// ── Game actions ──────────────────────────────────────

export async function movePlayer(sessionId: string, dx: number, dy: number) {
  const r = await fetch(`${BASE}/game/${sessionId}/move`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ dx, dy }),
  });
  return r.json();
}

export async function attackEnemy(sessionId: string, enemyId: number, abilityIndex = -1) {
  const r = await fetch(`${BASE}/game/${sessionId}/attack`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enemyId, abilityIndex }),
  });
  return r.json();
}

export async function usePotion(sessionId: string, enemyId: number) {
  const r = await fetch(`${BASE}/game/${sessionId}/potion`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enemyId }),
  });
  return r.json();
}

export async function useItem(sessionId: string, itemIndex: number) {
  const r = await fetch(`${BASE}/game/${sessionId}/use-item`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ itemIndex }),
  });
  return r.json();
}

export async function unequipItem(sessionId: string, slot: string) {
  const r = await fetch(`${BASE}/game/${sessionId}/unequip`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slot }),
  });
  return r.json();
}

export async function getNpcDialogue(sessionId: string, npcId: number) {
  const r = await fetch(`${BASE}/game/${sessionId}/dialogue`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ npcId }),
  });
  return r.json();
}

export async function advanceChapter(sessionId: string) {
  const r = await fetch(`${BASE}/game/${sessionId}/advance-chapter`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
  });
  return r.json();
}
