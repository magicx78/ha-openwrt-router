/**
 * layoutApi.ts — client of /api/openwrt_router/layout: the arrangement of the
 * router cards that an administrator saved for everyone (panel_layout.py).
 */

import { apiRequest, type HassLike } from '../api';
import { type Offsets, parseOffsets } from './nodeOffsets';

export interface LayoutApi {
  isAdmin(): boolean;
  load(): Promise<Offsets>;
  save(offsets: Offsets): Promise<Offsets>;
}

const read = (body: { offsets?: unknown }): Offsets => parseOffsets(JSON.stringify(body?.offsets ?? {}));

export function createLayoutApi(getHass: () => HassLike | null): LayoutApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: async () => read(await apiRequest(getHass, 'GET', 'openwrt_router/layout')),
    save: async offsets => read(await apiRequest(getHass, 'POST', 'openwrt_router/layout', { offsets })),
  };
}
