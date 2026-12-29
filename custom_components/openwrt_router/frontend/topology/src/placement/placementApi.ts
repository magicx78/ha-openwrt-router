/** placementApi.ts — client of /api/openwrt_router/placement (placement.py), administrators only. */

import { TopologyFetchError, apiRequest, hassAccessToken, type HassLike } from '../api';

export type Quality = 'good' | 'fair' | 'poor' | 'unknown';

export interface Room {
  id: string;
  name: string;
  signal: number;
  quality: Quality;
  router: string;
  band: string | null;
  at: number;
  confirmed: boolean;
  better: string | null;
  near: string | null;
  /** No steady Wi-Fi there; `signal` is then no number to show. */
  lost?: boolean;
  speed_mbps?: number | null;
  ping_ms?: number | null;
  jitter_ms?: number | null;
  /** The measurement this one replaced, and what became of the reception since. */
  before?: Before | null;
  change?: 'better' | 'same' | 'worse';
}

export type Before = Pick<Room, 'signal' | 'quality' | 'router' | 'band' | 'at' | 'lost' | 'speed_mbps' | 'ping_ms'>;

/** What the browser timed in a room; null = not measured. */
export interface Tempo { speed_mbps: number | null; ping_ms: number | null; jitter_ms: number | null }

export interface PlacementAdvice {
  kind: 'recheck' | 'place_in' | 'place_between' | 'place_near';
  rooms: string[];
  place: string | null;
  router: string | null;
}

/** "likely": the kind of device this page is open on; "carried": another phone or tablet, or one that may be. */
export type DeviceGroup = 'likely' | 'carried' | 'other';

export interface WalkDevice {
  mac: string;
  name: string | null;
  vendor: string | null;
  private: boolean;
  router: string;
  quality: Quality;
  group: DeviceGroup;
  /** Seconds since it joined; only in the answer of find(). */
  joined_s?: number;
}

export interface Found { devices: WalkDevice[]; unreadable: number }

export interface Overview {
  /** The device this page is open on; null when it cannot be told. */
  device: string | null;
  devices: WalkDevice[];
  areas: string[];
  routers: number;
  rooms: Room[];
  advice: PlacementAdvice[];
}

export interface Sample {
  status: 'ok' | 'stale' | 'not_found';
  signal?: number;
  quality?: Quality;
  router?: string;
  band?: string | null;
  ssid?: string | null;
  /** Rate between router and phone in Mbit/s, towards the phone and back. */
  down_mbps?: number | null;
  up_mbps?: number | null;
  unreadable?: number;
  samples: number;
  needed: number;
}

export interface PlacementApi {
  load(): Promise<Overview>;
  /** Who has just joined the Wi-Fi (switched off and on)? */
  find(): Promise<Found>;
  /** The device with the IP or MAC address the user typed. */
  address(address: string): Promise<{ mac: string }>;
  sample(mac: string, restart: boolean): Promise<Sample>;
  /** Loads filler bytes from Home Assistant and times that; ends early on a slow link. */
  timed(bytes: number): Promise<{ bytes: number; ms: number }>;
  keep(mac: string, name: string, tempo?: Tempo): Promise<Overview>;
  /** No measurement came about in this room. */
  unsteady(mac: string, name: string): Promise<Overview>;
  near(id: string, near: string | null): Promise<Overview>;
  remove(id: string | null): Promise<Overview>;
}

const BASE = 'openwrt_router/placement';
/** Without Wi-Fi a request can hang for a minute; the walk must not. */
export const TIMEOUT_MS = 8000;

export function withTimeout<T>(work: Promise<T>, ms = TIMEOUT_MS): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const late = new Promise<never>((_resolve, reject) => {
    timer = setTimeout(() => reject(new TopologyFetchError('timeout', null)), ms);
  });
  return Promise.race([work, late]).finally(() => clearTimeout(timer));
}

/** A download longer than this is stopped: what has arrived by then is enough. */
export const TIMED_MS = 1500;

async function timed(hass: HassLike | null, bytes: number): Promise<{ bytes: number; ms: number }> {
  const stop = new AbortController();
  let late = false;
  const timer = setTimeout(() => { late = true; stop.abort(); }, TIMED_MS);
  const start = performance.now();
  let got = 0;
  let end = start;
  try {
    const answer = await window.fetch(`/api/${BASE}/load?bytes=${bytes}`, {
      headers: { Authorization: `Bearer ${hassAccessToken(hass) ?? ''}` }, cache: 'no-store', signal: stop.signal,
    });
    if (!answer.ok || !answer.body) throw new TopologyFetchError(`HTTP ${answer.status}`, answer.status);
    const reader = answer.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      got += value.length;
      end = performance.now();
    }
  } catch (err) {
    if (!late || got === 0) throw err;
    end = performance.now();
  } finally {
    clearTimeout(timer);
  }
  return { bytes: got, ms: end - start };
}

export function createPlacementApi(getHass: () => HassLike | null): PlacementApi {
  const post = <T,>(route: string, body: Record<string, unknown>): Promise<T> =>
    withTimeout(apiRequest<T>(getHass, 'POST', `${BASE}/${route}`, body));
  return {
    load: () => apiRequest(getHass, 'GET', BASE),
    find: () => post('find', {}),
    sample: (mac, restart) => post('sample', { mac, restart }),
    address: address => post('address', { address }),
    timed: bytes => timed(getHass(), bytes),
    keep: (mac, name, tempo) => post('room', { mac, name, ...tempo }),
    unsteady: (mac, name) => post('room', { mac, name, unsteady: true }),
    near: (id, near) => post('near', { id, near }),
    remove: id => post('remove', { id }),
  };
}
