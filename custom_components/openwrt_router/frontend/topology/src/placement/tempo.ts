/**
 * tempo.ts — how fast is the way from this phone to Home Assistant right now?
 * A browser cannot read its Wi-Fi, but it can time requests: five tiny ones
 * give answer time and jitter, one short download gives the speed.
 */

import type { PlacementApi, Tempo } from './placementApi';

export interface TempoPoint {
  /** Date.now() */
  at: number;
  /** Download in Mbit/s. */
  speed: number | null;
  /** Median answer time in ms. */
  ping: number | null;
  /** Mean step from one answer time to the next, in ms. */
  jitter: number | null;
}

/** What the chart shows. */
export const TEMPO_WINDOW_MS = 60_000;
const PINGS = 5;
const PING_GAP_MS = 50;
export const MIN_BYTES = 128 * 1024;
/** The server's own limit is the same (placement.LOAD_MAX_BYTES). */
export const MAX_BYTES = 4 * 1024 * 1024;
/** One download is meant to take about this long. */
const AIM_MS = 250;
/** Fewer bytes than this say nothing about the speed. */
const ENOUGH_BYTES = 16 * 1024;

const round = (v: number): number => Math.round(v * 10) / 10;

export function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const s = [...values].sort((a, b) => a - b);
  const mid = s.length >> 1;
  return round(s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2);
}

export function jitterOf(times: number[]): number | null {
  if (times.length < 2) return null;
  const steps = times.slice(1).map((t, i) => Math.abs(t - times[i]));
  return round(steps.reduce((a, b) => a + b, 0) / steps.length);
}

/** Mbit/s of one download; the answer time is not part of the transfer. */
export function speedOf(bytes: number, ms: number, ping: number): number | null {
  if (bytes < ENOUGH_BYTES) return null;
  // Not below a third of the whole: a late ping must not make it look faster.
  const transfer = Math.max(ms - ping, ms / 3, 1);
  return round((bytes * 8) / transfer / 1000);
}

/** Bytes of the next download, so that it stays short at any speed. */
export function nextSize(speed: number | null, last: number): number {
  const wish = speed === null ? last / 2 : (speed * 1000 * AIM_MS) / 8;
  return Math.round(Math.max(MIN_BYTES, Math.min(MAX_BYTES, wish)));
}

const pause = (ms: number) => new Promise<void>(done => { setTimeout(done, ms); });

/** One point of the chart. Without an answer the point says so with null. */
export async function probe(api: Pick<PlacementApi, 'timed'>, size: number, gapMs = PING_GAP_MS): Promise<TempoPoint> {
  const none = { at: Date.now(), speed: null, ping: null, jitter: null };
  const times: number[] = [];
  try {
    // The first one wakes the phone's radio and does not count.
    for (let i = 0; i <= PINGS; i += 1) {
      const { ms } = await api.timed(1);
      if (i > 0) times.push(ms);
      await pause(gapMs);
    }
    const ping = median(times);
    const load = await api.timed(size);
    return { at: Date.now(), speed: speedOf(load.bytes, load.ms, ping ?? 0), ping, jitter: jitterOf(times) };
  } catch {
    return { ...none, at: Date.now() };
  }
}

/** The medians since `since`: what is kept with a room. */
export function tempoSince(points: TempoPoint[], since: number): Tempo {
  const of = (key: 'speed' | 'ping' | 'jitter') =>
    median(points.filter(p => p.at >= since).map(p => p[key]).filter((v): v is number => v !== null));
  return { speed_mbps: of('speed'), ping_ms: of('ping'), jitter_ms: of('jitter') };
}

const KEY = 'openwrt-placement-tempo';

/** On unless switched off; through the Home Assistant cloud only when wanted, as it would cost internet traffic. */
export function loadTempoOn(host = typeof location !== 'undefined' ? location.hostname : ''): boolean {
  let kept: string | null = null;
  try { kept = localStorage.getItem(KEY); } catch { /* not remembered */ }
  return kept === null ? !host.endsWith('.ui.nabu.casa') : kept === 'on';
}

export function saveTempoOn(on: boolean): void {
  try { localStorage.setItem(KEY, on ? 'on' : 'off'); } catch { /* not remembered */ }
}

// ── Chart ────────────────────────────────────────────────────────────────

/** The round number at or above the highest value: 1, 2, 5, 10, 20 … */
export function niceTop(values: number[]): number {
  const high = Math.max(1, ...values);
  const base = 10 ** Math.floor(Math.log10(high));
  return [1, 2, 5, 10].map(f => f * base).find(v => v >= high) ?? 10 * base;
}

/** Lines of the last minute in a box; a missing value interrupts the line. */
export function chartLines(points: TempoPoint[], key: 'speed' | 'ping', now: number, width: number, height: number): { lines: string[][]; top: number } {
  const recent = points.filter(p => now - p.at <= TEMPO_WINDOW_MS);
  const top = niceTop(recent.map(p => p[key] ?? 0));
  const lines: string[][] = [];
  let line: string[] | null = null;
  for (const p of recent) {
    const v = p[key];
    if (v === null) { line = null; continue; }
    if (line === null) { line = []; lines.push(line); }
    line.push(`${(width - ((now - p.at) / TEMPO_WINDOW_MS) * width).toFixed(1)},${(height - (v / top) * height).toFixed(1)}`);
  }
  return { lines, top };
}

export const numberText = (v: number): string => v.toLocaleString('de-DE', { maximumFractionDigits: v < 10 ? 1 : 0 });
