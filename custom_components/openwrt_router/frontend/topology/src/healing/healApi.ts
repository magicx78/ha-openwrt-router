/**
 * healApi.ts — types and client of the one Self-Healing choice
 * (docs/self-healing.md, section 19): watch, ask first, or repair the safe
 * thing automatically. Used by the card in "Einfach" and by the section in
 * the expert tab, so both show and set the same thing. The guided repair
 * uses the routes of the Self-Healing tab (shApi, shWriteApi).
 */

import { apiRequest, type HassLike } from '../api';
import { createShApi } from '../enterprise/selfhealing/shApi.ts';
import { createShWriteApi } from '../enterprise/selfhealing/shWriteApi.ts';
import type { ShApi, ShHass, ShWriteApi } from '../enterprise/selfhealing/shTypes';

export type Choice = 'watch' | 'ask' | 'auto';
export type Outcome = 'would_repair' | 'waiting' | 'ask' | 'started' | 'gone';

export interface Fault {
  action_id: string;
  router_id: string;
  name: string | null;
  since: number;
  /** null: not judged yet. */
  outcome: Outcome | null;
  reasons: string[];
}

export interface Repair {
  action_id: string;
  router_id: string;
  name: string | null;
  state: string;
  automatic: boolean;
  updated_at: number;
}

export interface DryRunRow {
  router_id: string;
  name: string | null;
  outcome: Outcome;
  reasons: string[];
  checks: string[];
  first_at: number;
  last_at: number;
}

export interface Automation {
  status: 'on' | 'module_disabled';
  generated_at: number;
  write_path_released: boolean;
  auto_released: boolean;
  /** Only the routers with `released` can be repaired, the others are only watched. */
  trial?: boolean;
  choice: Choice | 'mixed';
  counts: { routers: number; watch: number; ask: number; auto: number; faults: number; waiting_approval: number };
  viewer?: { admin: boolean; session: boolean };
  /** Administrators only. */
  limits?: { min_fault_age_s: number; per_router_24h: number; fleet_24h: number };
  routers?: { router_id: string; name: string | null; choice: Choice; effective: Choice; held: boolean; released?: boolean }[];
  faults?: Fault[];
  repairs?: Repair[];
  dry_run?: DryRunRow[];
}

export interface HealApi {
  isAdmin(): boolean;
  load(): Promise<Automation>;
  /** Without a router: every loaded router. `consent` is needed for "auto". */
  choose(choice: Choice, consent: boolean, routerId?: string): Promise<void>;
  read: ShApi;
  write: ShWriteApi;
}

const PATH = 'openwrt_router/enterprise/selfhealing/v1/automation';

export function createHealApi(getHass: () => HassLike | null): HealApi {
  const hass = getHass as unknown as () => ShHass | null;
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: () => apiRequest<Automation>(getHass, 'GET', PATH),
    choose: async (choice, consent, routerId) => {
      await apiRequest(getHass, 'POST', PATH, {
        choice,
        ...(routerId ? { router_id: routerId } : {}),
        ...(choice === 'auto' && consent ? { standing_consent: true } : {}),
      });
    },
    read: createShApi(hass),
    write: createShWriteApi(hass),
  };
}
