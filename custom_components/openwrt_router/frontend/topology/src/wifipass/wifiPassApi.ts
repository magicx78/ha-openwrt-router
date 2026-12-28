/**
 * wifiPassApi.ts — types and client of /api/openwrt_router/wifi_password
 * (docs/wifi-password.md). Administrators only. The password goes one way:
 * no answer ever holds it.
 */

import { apiRequest, type HassLike } from '../api';

export interface WifiNetwork {
  ssid: string;
  routers: number;
  active: boolean;
  /** Devices connected right now. */
  devices: number;
}

export type RouterState = 'waiting' | 'ready' | 'changed' | 'saved' | 'old' | 'without' | 'skipped' | 'unclear' | 'error';

export interface RunRouter {
  entry_id: string;
  title: string;
  state: RouterState;
  reason: string | null;
}

export interface RunDevice {
  mac: string;
  name: string | null;
  back: boolean;
}

export type RunPhase = 'checking' | 'preparing' | 'applying' | 'verifying' | 'saving' | 'going_back';

export interface PasswordRun {
  ssid: string;
  started_at: number;
  finished_at: number | null;
  state: 'running' | 'done' | 'failed' | 'reverted' | 'mixed' | 'interrupted';
  phase: RunPhase;
  reason: string | null;
  routers: RunRouter[];
  /** Other networks with the old password; they keep it. */
  same_elsewhere: string[];
  devices: RunDevice[];
}

export interface PasswordState {
  /** The delivery latch: false = nothing can be started yet. */
  released: boolean;
  networks: WifiNetwork[];
  /** All routers of this installation. */
  routers: number;
  run: PasswordRun | null;
}

export interface WifiPassApi {
  isAdmin(): boolean;
  load(): Promise<PasswordState>;
  /** ``skip``: routers that did not answer and are left out on purpose. */
  change(ssid: string, password: string, skip?: string[]): Promise<PasswordState>;
  dismiss(): Promise<PasswordState>;
}

const PATH = 'openwrt_router/wifi_password';

export function createWifiPassApi(getHass: () => HassLike | null): WifiPassApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: () => apiRequest(getHass, 'GET', PATH),
    change: (ssid, password, skip = []) => apiRequest(getHass, 'POST', `${PATH}/change`, { ssid, password, skip }),
    dismiss: () => apiRequest(getHass, 'POST', `${PATH}/dismiss`, {}),
  };
}
