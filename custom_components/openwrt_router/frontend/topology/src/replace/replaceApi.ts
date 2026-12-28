/**
 * replaceApi.ts — types and client of /api/openwrt_router/replace
 * (docs/replace-router.md). Administrators only. No answer holds a password.
 */

import { apiRequest, type HassLike } from '../api';

/** ready: the last backup is enough. locked: encrypted, passphrase needed. no_archive: only the readable part. */
export type BackupState = 'ready' | 'locked' | 'no_archive' | 'none';

export interface ReplaceRouter {
  entry_id: string;
  title: string;
  online: boolean;
  backup: BackupState;
  backup_at: string | null;
  model: string | null;
}

export interface PlanItem {
  code: string;
  state: 'taken' | 'changed' | 'missing';
  names: string[];
}

export interface PortRow {
  old: string;
  new: string | null;
  job: 'lan' | 'wan' | 'vlan';
}

export interface ReplacePlan {
  preview_id: string;
  old: string;
  target: string;
  backup_at: string;
  old_model: string | null;
  new_model: string;
  /** null: the router gets its address from another one. */
  address: string | null;
  gateway: boolean;
  items: PlanItem[];
  ports: PortRow[];
  new_ports: string[];
  /** Some sockets carry a network of their own: the choice matters. */
  ports_matter: boolean;
}

export type ReplacePhase = 'checking' | 'preparing' | 'restarting' | 'verifying' | 'saving' | 'going_back';

export interface ReplaceRun {
  old: string;
  target: string;
  old_title: string;
  target_title: string;
  model: string;
  started_at: number;
  finished_at: number | null;
  state: 'running' | 'done' | 'failed' | 'reverted' | 'unclear' | 'interrupted';
  phase: ReplacePhase;
  reason: string | null;
  warnings: string[];
  wifi: number;
  wifi_expected: number;
  can_undo: boolean;
  /** The new router had an entry of its own; it goes away at the end. */
  extra_entry: boolean;
}

export interface ReplaceState {
  released: boolean;
  routers: ReplaceRouter[];
  run: ReplaceRun | null;
}

export type PortChoice = Record<string, string | null>;

export interface ReplaceApi {
  isAdmin(): boolean;
  load(): Promise<ReplaceState>;
  preview(old: string, target: string, ports?: PortChoice): Promise<ReplacePlan>;
  startFile(old: string): Promise<{ name: string; content: string }>;
  start(previewId: string): Promise<ReplaceState>;
  undo(): Promise<ReplaceState>;
  close(): Promise<ReplaceState>;
}

const PATH = 'openwrt_router/replace';

export function createReplaceApi(getHass: () => HassLike | null): ReplaceApi {
  const post = <T>(path: string, body: Record<string, unknown> = {}) => apiRequest<T>(getHass, 'POST', `${PATH}/${path}`, body);
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: () => apiRequest(getHass, 'GET', PATH),
    preview: (old, target, ports = {}) => post('preview', { old, target, ports }),
    startFile: old => post('start_file', { old }),
    start: previewId => post('start', { preview_id: previewId }),
    undo: () => post('undo'),
    close: () => post('close'),
  };
}
