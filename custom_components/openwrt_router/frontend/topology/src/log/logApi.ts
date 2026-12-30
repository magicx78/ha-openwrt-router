/** logApi.ts — client of /api/openwrt_router/log (docs/log.md), administrators only. No call reaches a router. */

import { apiRequest, type HassLike } from '../api';
import { parsePage, parseSettings, queryString, type LogPage, type LogQuery, type LogSettings, type LogSwitch } from './logModel';

export interface LogApi {
  page(q: LogQuery & { sources?: readonly string[] }, nowMs: number, limit: number, cursor?: string | null): Promise<LogPage>;
  settings(): Promise<LogSettings>;
  change(change: Partial<Record<LogSwitch, boolean>>): Promise<LogSettings>;
  /** One device by its MAC address, or everything. */
  forget(mac: string | null): Promise<LogSettings>;
}

const BASE = 'openwrt_router/log';

export function createLogApi(getHass: () => HassLike | null): LogApi {
  return {
    page: (q, nowMs, limit, cursor = null) => apiRequest<unknown>(getHass, 'GET', `${BASE}?${queryString(q, nowMs, limit, cursor)}`).then(parsePage),
    settings: () => apiRequest<unknown>(getHass, 'GET', `${BASE}/settings`).then(parseSettings),
    change: change => apiRequest<unknown>(getHass, 'POST', `${BASE}/settings`, change).then(parseSettings),
    forget: mac => apiRequest<unknown>(getHass, 'POST', `${BASE}/delete`, mac === null ? { all: true } : { mac }).then(parseSettings),
  };
}
