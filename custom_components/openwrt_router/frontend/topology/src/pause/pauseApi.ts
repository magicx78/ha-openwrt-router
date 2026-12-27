/**
 * pauseApi.ts — client of /api/openwrt_topology/internet_pause (pause_views.py).
 * The backend decides who may switch or set up what; this only asks.
 */

import { panelRequest, TopologyFetchError, type HassLike } from '../api';

export type PauseState = 'online' | 'paused' | 'unknown';

export interface PauseDevice {
  id: string;
  name: string;
  /** What the router confirmed. */
  state: PauseState;
  /** Administrators only. */
  mac?: string;
}

export interface PauseCandidate {
  mac: string;
  /** Empty when the device gave no name. */
  name: string;
  /** An address the device itself may change one day. */
  private_mac: boolean;
}

export interface PauseGateway {
  id: string;
  name: string;
  enabled: boolean;
  can_switch: boolean;
  error: string | null;
  devices: PauseDevice[];
  /** Administrators only. */
  candidates?: PauseCandidate[];
  all_users?: boolean;
}

export interface PauseOverview {
  gateways: PauseGateway[];
  can_manage: boolean;
}

export interface PauseChoice { mac: string; name: string }
export interface RouterFile { path: string; text: string }
/** Either the router's SSH key to confirm first, or what to agree to. */
export type SetupQuestion = { host_key: string } | { approval: string; files: RouterFile[] };

export interface PauseApi {
  overview(): Promise<PauseOverview>;
  set(gateway: string, device: string, paused: boolean): Promise<PauseOverview>;
  choose(gateway: string, devices: PauseChoice[], allUsers: boolean): Promise<PauseOverview>;
  ask(gateway: string, remove: boolean): Promise<SetupQuestion>;
  confirmKey(gateway: string, fingerprint: string): Promise<unknown>;
  run(gateway: string, approval: string): Promise<PauseOverview>;
}

export function createPauseApi(getHass: () => HassLike | null): PauseApi {
  const post = <T,>(route: string, body: Record<string, unknown>): Promise<T> =>
    panelRequest(getHass, 'POST', `internet_pause/${route}`, body);
  return {
    overview: () => panelRequest(getHass, 'GET', 'internet_pause'),
    set: (gateway, device, paused) => post('switch', { gateway, device, paused }),
    choose: (gateway, devices, allUsers) => post('devices', { gateway, devices, all_users: allUsers }),
    ask: (gateway, remove) => post('setup', { gateway, step: 'request', remove }),
    confirmKey: (gateway, fingerprint) => post('setup', { gateway, step: 'confirm_key', fingerprint }),
    run: (gateway, approval) => post('setup', { gateway, step: 'run', approval }),
  };
}

const ERROR_TEXT: Record<string, string> = {
  not_allowed: 'Das dürfen nur Administratoren.',
  protected: 'Dieses Gerät lässt sich nicht pausieren. Es ist Home Assistant selbst oder ein Router.',
  too_many: 'Mehr als 32 Geräte gehen nicht.',
  not_released: 'Die Internet-Pause ist in dieser Version gesperrt. Du kannst nur das Hilfsprogramm vom Router entfernen.',
  not_ready: 'Der Router wird gerade neu geladen. Versuche es in einer Minute noch einmal.',
  repair_running: 'Gerade läuft eine Reparatur am Router. Versuche es danach noch einmal.',
  no_answer: 'Der Router hat nicht geantwortet. Ob es geklappt hat, ist unbekannt.',
  not_installed: 'Das Hilfsprogramm fehlt auf dem Router, zum Beispiel nach einer neuen Firmware. Ein Administrator kann es neu einrichten.',
  no_wan: 'Der Router findet seinen Internet-Anschluss nicht.',
  unsupported: 'Dieser Router kann das nicht. Nötig ist OpenWrt 22.03 oder neuer.',
  foreign_file: 'Auf dem Router liegt an dieser Stelle schon eine fremde Datei. Sie wurde nicht verändert.',
  ssh_failed: 'Die SSH-Verbindung zum Router hat nicht geklappt. Prüfe, ob SSH am Router an ist.',
  host_key: 'Der Router meldet sich mit einem anderen SSH-Schlüssel als bisher. Zum Schutz wurde nichts gemacht.',
  host_key_changed: 'Der SSH-Schlüssel hat sich gerade geändert. Beginne noch einmal von vorn.',
  not_confirmed: 'Der Router hat es nicht bestätigt. Versuche es in einer Minute noch einmal.',
  expired: 'Das hat zu lange gedauert. Beginne noch einmal von vorn.',
  core_not_running: 'Home Assistant startet noch. Versuche es in einer Minute noch einmal.',
};

export function pauseErrorText(code: string | null | undefined): string {
  return (code && ERROR_TEXT[code]) || 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.';
}

export function pauseErrorCode(err: unknown): string | null {
  return err instanceof TopologyFetchError ? err.code ?? null : null;
}
