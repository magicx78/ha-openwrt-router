/**
 * weeklyApi.ts — types and client of /api/openwrt_router/weekly
 * (docs/weekly-report.md). Reading is open to everyone who may see the
 * panel; the notification switch is for administrators.
 */

import { apiRequest, type HassLike } from '../api';
import type { Severity } from '../types';

export interface WeeklyDay {
  date: string;
  /** Part of the day Home Assistant was watching (0 … 1). */
  ratio: number;
  rx: number | null;
  tx: number | null;
  peak: number | null;
  down_s: number;
}

export interface WeeklyRouter {
  id: string;
  name: string;
  /** Part of the week something is known about this router (0 … 1). */
  ratio: number;
  up_s: number;
  down_s: number;
  /** Seconds the WAN counters cover. */
  wan_s: number;
  /** WAN bytes: rx = download. null = not measured. */
  rx: number | null;
  tx: number | null;
}

export interface WeeklyDevice {
  ts: number;
  mac: string;
  name: string | null;
  router: string | null;
  private: boolean;
  /** Manufacturer from the MAC; missing in reports of an older version. */
  vendor?: string | null;
}

export interface WeeklyGroup {
  type: string;
  severity: Severity;
  count: number;
  duration_s: number;
  /** How many were still going on at the end of the week. */
  open: number;
  routers: string[];
}

export interface WeeklyIncident {
  type: string;
  severity: Severity;
  routers: string[];
  start: number;
  end: number | null;
  duration_s: number;
}

export interface WeeklyIncidents {
  info: number;
  warning: number;
  critical: number;
  groups: WeeklyGroup[];
  items: WeeklyIncident[];
  items_total: number;
}

export interface WeeklyReport {
  start: string;
  end: string;
  final: boolean;
  /** When the report was made; the running day is only as long as this. */
  generated_at?: number;
  recorded_from: number | null;
  coverage: { ratio: number; incidents: number };
  days: WeeklyDay[];
  routers: WeeklyRouter[];
  devices_peak: number | null;
  new_devices: { count: number; items: WeeklyDevice[] };
  /** Measured by the internet log; null (or absent) without that log. */
  internet?: { ratio: number; offline_s: number; availability_pct: number | null; recorded_from: number | null } | null;
  /** null = nobody was looking, not "none". */
  incidents: WeeklyIncidents | null;
}

export interface WeeklyData {
  generated_at: number;
  time_zone: string | null;
  settings: { notify: boolean };
  current: WeeklyReport;
  reports: WeeklyReport[];
}

export interface WeeklyApi {
  isAdmin(): boolean;
  load(): Promise<WeeklyData>;
  setNotify(on: boolean): Promise<{ notify: boolean }>;
}

export function createWeeklyApi(getHass: () => HassLike | null): WeeklyApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: () => apiRequest(getHass, 'GET', 'openwrt_router/weekly'),
    setNotify: on => apiRequest(getHass, 'POST', 'openwrt_router/weekly/settings', { notify: on }),
  };
}
