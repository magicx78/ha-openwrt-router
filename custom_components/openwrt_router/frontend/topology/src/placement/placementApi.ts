/** placementApi.ts — client of /api/openwrt_router/placement (placement.py), administrators only. */

import { TopologyFetchError, apiRequest, type HassLike } from '../api';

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
}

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
  unreadable?: number;
  samples: number;
  needed: number;
}

export interface PlacementApi {
  load(): Promise<Overview>;
  /** Who has just joined the Wi-Fi (switched off and on)? */
  find(): Promise<Found>;
  sample(mac: string, restart: boolean): Promise<Sample>;
  keep(mac: string, name: string): Promise<Overview>;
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

export function createPlacementApi(getHass: () => HassLike | null): PlacementApi {
  const post = <T,>(route: string, body: Record<string, unknown>): Promise<T> =>
    withTimeout(apiRequest<T>(getHass, 'POST', `${BASE}/${route}`, body));
  return {
    load: () => apiRequest(getHass, 'GET', BASE),
    find: () => post('find', {}),
    sample: (mac, restart) => post('sample', { mac, restart }),
    keep: (mac, name) => post('room', { mac, name }),
    unsteady: (mac, name) => post('room', { mac, name, unsteady: true }),
    near: (id, near) => post('near', { id, near }),
    remove: id => post('remove', { id }),
  };
}
