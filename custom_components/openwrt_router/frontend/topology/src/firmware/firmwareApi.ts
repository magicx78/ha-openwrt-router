/**
 * firmwareApi.ts — types and client of /api/openwrt_router/firmware
 * (docs/firmware-update.md). All four routes are for administrators.
 */

import { apiRequest, type HassLike } from '../api';

export interface FirmwareRouter {
  entry_id: string;
  title: string;
  installed: string | null;
  target: string | null;
  /** Why it cannot be updated here; null = it can. */
  blocked: string | null;
  gateway: boolean;
  hops: number | null;
}

export interface FirmwareCheckItem {
  entry_id: string;
  title: string;
  installed: string;
  target: string;
  error: string | null;
  /** Files somebody put on the router that the update drops. */
  lost: string[];
  detail: string;
}

export interface FirmwareCheck {
  backup: boolean;
  /** This check installs "owut" where it is missing. */
  prepare?: boolean;
  items: FirmwareCheckItem[];
  state: 'running' | 'ready' | 'failed';
  reason: string | null;
  approval_id: string | null;
}

export type FirmwareStep =
  | 'waiting' | 'checking' | 'backup' | 'building' | 'installing' | 'restarting' | 'verifying'
  | 'done' | 'failed' | 'skipped';

export interface FirmwareRunItem {
  entry_id: string;
  title: string;
  installed: string;
  target: string;
  step: FirmwareStep;
  since: number | null;
  failed_at: string | null;
  reason: string | null;
  detail: string;
}

export interface FirmwareRun {
  backup: boolean;
  started_at: number;
  finished_at: number | null;
  items: FirmwareRunItem[];
  state: 'running' | 'done' | 'failed' | 'stopped' | 'interrupted';
  stopping: boolean;
}

export interface FirmwareState {
  /** The delivery latch: false = nothing can be started yet. */
  released: boolean;
  /** Only the routers of the supervised first runs are open, with a backup. */
  trial?: boolean;
  /** In the order of a run: the gateway last. */
  routers: FirmwareRouter[];
  check: FirmwareCheck | null;
  run: FirmwareRun | null;
}

export interface FirmwareApi {
  isAdmin(): boolean;
  load(): Promise<FirmwareState>;
  /** ``prepare``: install OpenWrt's "owut" where it is missing, then check. */
  check(routers: string[], backup: boolean, prepare?: boolean): Promise<FirmwareState>;
  start(approvalId: string): Promise<FirmwareState>;
  stop(): Promise<FirmwareState>;
  /** Clears the result of the last run. */
  dismiss(): Promise<FirmwareState>;
}

const PATH = 'openwrt_router/firmware';

export function createFirmwareApi(getHass: () => HassLike | null): FirmwareApi {
  const post = (path: string, body: unknown): Promise<FirmwareState> =>
    apiRequest(getHass, 'POST', `${PATH}/${path}`, body);
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: () => apiRequest(getHass, 'GET', PATH),
    check: (routers, backup, prepare = false) => post('check', prepare ? { routers, backup, prepare } : { routers, backup }),
    start: approvalId => post('start', { approval_id: approvalId }),
    stop: () => post('stop', {}),
    dismiss: () => post('stop', { dismiss: true }),
  };
}
