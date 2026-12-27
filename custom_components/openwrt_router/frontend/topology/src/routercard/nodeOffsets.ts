/**
 * nodeOffsets.ts — where the owner moved a router card to.
 *
 * The flex layout still places every card; a moved card keeps an offset
 * (logical pixels, before zoom) on top of that place. Two arrangements: the
 * one an administrator saved for everyone (layoutApi.ts) and the one of this
 * browser (localStorage), which wins. "Anordnung zurücksetzen" clears the
 * browser's. A storage that throws (private mode, blocked site data) just
 * means nothing is remembered.
 */

export interface Offset { x: number; y: number }
export type Offsets = Readonly<Record<string, Offset>>;

export const OFFSETS_KEY = 'openwrt-topology-node-offsets-v1';
export const MOTION_KEY = 'openwrt-topology-motion-off';
/** Pointer travel before a press on the card head becomes a move (px). */
export const DRAG_THRESHOLD = 4;
/** Arrow keys on a focused card head move it by this much (with Shift: ×4). */
export const KEY_STEP = 10;
const LIMIT = 20000;

function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? Math.max(-LIMIT, Math.min(LIMIT, v)) : null;
}

/** Offsets from stored text; anything malformed is dropped, never thrown. */
export function parseOffsets(raw: string | null | undefined): Offsets {
  if (!raw) return {};
  let data: unknown;
  try { data = JSON.parse(raw); } catch { return {}; }
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {};
  const out: Record<string, Offset> = {};
  for (const [id, v] of Object.entries(data as Record<string, unknown>)) {
    if (!v || typeof v !== 'object') continue;
    const x = num((v as Offset).x), y = num((v as Offset).y);
    if (x == null || y == null || (Math.abs(x) < 0.5 && Math.abs(y) < 0.5)) continue;
    out[id] = { x: Math.round(x), y: Math.round(y) };
  }
  return out;
}

/** A copy with the card's offset set; (0, 0) removes it. */
export function withOffset(offsets: Offsets, id: string, x: number, y: number): Offsets {
  const nx = num(x) ?? 0, ny = num(y) ?? 0;
  const out: Record<string, Offset> = { ...offsets };
  if (Math.abs(nx) < 0.5 && Math.abs(ny) < 0.5) delete out[id];
  else out[id] = { x: Math.round(nx), y: Math.round(ny) };
  return out;
}

export function hasOffsets(offsets: Offsets): boolean {
  return Object.keys(offsets).length > 0;
}

/** Stable text of the offsets, for effect dependencies. */
export function offsetsKey(offsets: Offsets): string {
  return Object.keys(offsets).sort().map(id => `${id}:${offsets[id].x},${offsets[id].y}`).join(';');
}

/** Pointer travel to logical offset: the zoom wrapper scales by `zoom`. */
export function dragTo(base: Offset, dxScreen: number, dyScreen: number, zoom: number): Offset {
  const z = zoom > 0 ? zoom : 1;
  return { x: base.x + dxScreen / z, y: base.y + dyScreen / z };
}

export function passedThreshold(dx: number, dy: number): boolean {
  return Math.hypot(dx, dy) >= DRAG_THRESHOLD;
}

/** Arrow key → move in logical px; null for any other key. */
export function keyStep(key: string, shift: boolean): Offset | null {
  const s = shift ? KEY_STEP * 4 : KEY_STEP;
  switch (key) {
    case 'ArrowLeft': return { x: -s, y: 0 };
    case 'ArrowRight': return { x: s, y: 0 };
    case 'ArrowUp': return { x: 0, y: -s };
    case 'ArrowDown': return { x: 0, y: s };
    default: return null;
  }
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

function store(): Store | null {
  try { return typeof localStorage !== 'undefined' ? localStorage : null; } catch { return null; }
}

export function loadOffsets(s: Store | null = store()): Offsets {
  try { return parseOffsets(s?.getItem(OFFSETS_KEY)); } catch { return {}; }
}

/** Was an arrangement of its own saved in this browser? */
export function hasOwnLayout(s: Store | null = store()): boolean {
  try { return s?.getItem(OFFSETS_KEY) != null; } catch { return false; }
}

export function sameOffsets(a: Offsets, b: Offsets): boolean {
  return offsetsKey(a) === offsetsKey(b);
}

/** Remembers what differs from the shared arrangement; the same is forgotten. */
export function saveOffsets(offsets: Offsets, s: Store | null = store(), shared: Offsets = {}): void {
  try {
    if (!s) return;
    if (!sameOffsets(offsets, shared)) s.setItem(OFFSETS_KEY, JSON.stringify(offsets));
    else s.removeItem(OFFSETS_KEY);
  } catch { /* nothing remembered */ }
}

export function loadMotionOff(s: Store | null = store()): boolean {
  try { return s?.getItem(MOTION_KEY) === '1'; } catch { return false; }
}

export function saveMotionOff(off: boolean, s: Store | null = store()): void {
  try {
    if (!s) return;
    if (off) s.setItem(MOTION_KEY, '1'); else s.removeItem(MOTION_KEY);
  } catch { /* nothing remembered */ }
}
