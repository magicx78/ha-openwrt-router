/**
 * vacationApi.ts — types and client of /api/openwrt_router/vacation
 * (docs/vacation-mode.md). Everyone who may see the panel learns whether the
 * holiday mode is on; everything else is for administrators.
 */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import { apiRequest, TopologyFetchError, type HassLike } from '../api';

export type NetworkBlock = 'uplink' | 'router' | 'home_assistant' | 'devices' | 'own_device';

export interface VacationNetwork {
  ssid: string;
  guest: boolean;
  on: boolean;
  /** Why it stays on during a holiday; null = may be off. */
  blocked: NetworkBlock | null;
  devices: number;
  /** Names of the cameras, sensors and so on in it. */
  needed: string[];
  not_switchable: string[];
}

export interface PortKey { entry_id: string; key: string }

export interface VacationPort extends PortKey {
  name: string;
  router: string;
  closed: boolean;
  blocked: 'home_assistant' | 'certificate' | 'router' | null;
}

export interface VacationNews {
  at: number;
  kind: string;
  data: Record<string, unknown>;
  sent: boolean;
}

export interface VacationSummary {
  from: number;
  to: number;
  internet: number;
  routers: number;
  devices: number;
  security: number;
}

export interface VacationChoice { networks: string[]; ports: PortKey[]; notify: string[] }

export interface VacationAdmin {
  set_up: boolean;
  networks: VacationNetwork[];
  ports: VacationPort[];
  /** A router lets Home Assistant switch its port forwards. */
  ports_option: boolean;
  targets: Array<{ id: string; name: string }>;
  chosen: VacationChoice;
  vpn: 'running' | 'problem' | 'off' | 'none';
  cloud: boolean;
  external_url: boolean;
  security: boolean;
  auto_channel: boolean;
  night_rest: boolean;
  off: { networks: string[]; ports: string[] };
  /** Should be back for a while and is not. */
  late: string[];
  news: VacationNews[];
  last: VacationSummary | null;
}

export interface VacationState {
  active: boolean;
  since: string | null;
  until: string | null;
  /** The holiday is over and something is still being switched on. */
  waking: boolean;
}

export type VacationData =
  | (VacationState & { can_manage: false })
  | (VacationState & VacationAdmin & { can_manage: true });
export type VacationAdminData = Extract<VacationData, { can_manage: true }>;

/** `until`: "2026-12-31T18:00" in Home Assistant's time zone, null = until ended. */
export interface VacationStart extends VacationChoice { until: string | null }

export interface VacationApi {
  load(): Promise<VacationData>;
  start(settings: VacationStart): Promise<VacationData>;
  stop(): Promise<VacationData>;
  dismiss(): Promise<VacationData>;
  test(notify: string[]): Promise<{ ok: boolean }>;
}

export function createVacationApi(getHass: () => HassLike | null): VacationApi {
  const post = <T,>(path: string, body: object = {}): Promise<T> => apiRequest(getHass, 'POST', `openwrt_router/vacation/${path}`, body);
  return {
    load: () => apiRequest(getHass, 'GET', 'openwrt_router/vacation'),
    start: settings => post('start', settings),
    stop: () => post('stop'),
    dismiss: () => post('dismiss'),
    test: notify => post('test', { notify }),
  };
}

export function vacationErrorText(err: unknown): string {
  // no answer came back (502, 504, connection lost): it may have arrived, so no advice to send it again
  if (isUnconfirmed(err)) return UNCONFIRMED_TEXT;
  const code = err instanceof TopologyFetchError ? err.code : undefined;
  switch (code) {
    case 'blocked': return 'Etwas aus deiner Auswahl wird im Urlaub gebraucht und muss an bleiben. Es wurde nichts geändert. Sieh dir die Auswahl bitte noch einmal an.';
    case 'last_network': return 'Ein eigenes WLAN muss an bleiben, sonst kommst du nach der Rückkehr nicht ins Netz. Es wurde nichts geändert.';
    case 'invalid_request': return 'Der Zeitpunkt der Rückkehr passt nicht. Er muss mindestens zehn Minuten und höchstens ein Jahr entfernt sein.';
    case 'authorization_denied': return 'Das dürfen nur Administratoren.';
    default: return 'Das hat nicht geklappt. Bitte versuche es noch einmal.';
  }
}
