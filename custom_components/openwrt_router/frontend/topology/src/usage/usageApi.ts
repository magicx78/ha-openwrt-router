/**
 * usageApi.ts — types and client of /api/openwrt_router/usage
 * (docs/internet-usage.md). Reading is open to everyone who may see the
 * panel; switching the measuring per device on is for administrators.
 */

import { apiRequest, type HassLike } from '../api';

export type Direction = 'down' | 'up';
export type DayState = 'usual' | 'more' | 'learning' | 'unmeasured';

export interface Verdict {
  state: DayState;
  /** What is more: the amount of the day, or the rate now for this hour. */
  reason: 'day' | 'now' | null;
  directions: Direction[];
}

export interface UsageDay {
  date: string;
  /** Bytes; null = not measured, never 0. */
  down: number | null;
  up: number | null;
  measured_s: number;
  /** Measured long enough to be compared with. */
  complete: boolean;
}

export interface Comparison {
  state: DayState;
  /** Complete days it is compared with. */
  days: number;
  median: number | null;
  highest: number | null;
  /** Above this many bytes the day counts as "more". */
  limit: number | null;
}

export interface UsageDays {
  days_needed: number;
  /** Oldest first, the last one is today. */
  days: UsageDay[];
  down: Comparison;
  up: Comparison;
}

export interface Cause {
  direction: Direction;
  who: 'device' | 'several' | 'not_wifi' | 'unclear';
  /** Index into devices.rows. */
  device: number | null;
}

export interface UsageDevice {
  /** null: the device is gone and no router knows it any more. */
  mac: string | null;
  ha_name: string | null;
  hostname: string | null;
  manufacturer: string | null;
  vendor: string | null;
  random_mac: boolean | null;
  router: string | null;
  last_seen: number | null;
  down_bps: number | null;
  up_bps: number | null;
  unusual: Direction[];
  windows: Record<'1h' | '24h' | '7d', { down: number | null; up: number | null }>;
}

export interface UsageData {
  generated_at: number;
  verdict: Verdict;
  now: { down_bps: number | null; up_bps: number | null; cause: Cause | null };
  day: UsageDays | null;
  devices: {
    state: 'off' | 'starting' | 'ready';
    routers_on: number;
    routers: number;
    /** Every router's Wi-Fi devices are measured. */
    all_wifi: boolean;
    measured_s: number;
    rows: UsageDevice[];
  };
}

export interface UsageApi {
  isAdmin(): boolean;
  load(): Promise<UsageData>;
  /** Switches Traffic Analytics on for every router. */
  enable(): Promise<UsageData>;
}

export function createUsageApi(getHass: () => HassLike | null): UsageApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: () => apiRequest(getHass, 'GET', 'openwrt_router/usage'),
    enable: () => apiRequest(getHass, 'POST', 'openwrt_router/usage/enable', {}),
  };
}
