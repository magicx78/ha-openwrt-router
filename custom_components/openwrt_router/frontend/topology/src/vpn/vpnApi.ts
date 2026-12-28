/**
 * vpnApi.ts — types and client of GET /api/openwrt_topology/vpn (vpn_status.py).
 * The backend leaves out what only administrators may see; no answer ever
 * holds a private or preshared key.
 */

import { panelRequest, type HassLike } from '../api';
import { createSetSwitch, type SetSwitch } from '../remote/switchApi';

export interface VpnPeer {
  /** null = the peer has no name on the router. */
  name: string | null;
  /** null = the router does not say. */
  connected: boolean | null;
  /** No connection since the tunnel was started. */
  never: boolean;
  /** Epoch seconds; null = never or unknown. */
  last_handshake: number | null;
  /** Bytes since the tunnel was started, seen from the router. */
  rx: number | null;
  tx: number | null;
  keepalive: number | null;
  /** Administrators only. */
  id?: string;
  key_hint?: string | null;
  endpoint?: string | null;
  allowed_ips?: string[];
}

/** An access made with the panel (vpn_devices.py). */
export interface MadeDevice {
  id: string;
  name: string;
  created: number | null;
}

export interface VpnDevicesInfo {
  /** Option "vpn_add_devices" of the router. */
  allowed: boolean;
  /** Internet names the router keeps up to date. */
  hosts: string[];
  made_here: MadeDevice[];
}

/** The answer comes once; `config` holds the private key of the new device. */
export interface NewDevice {
  id: string;
  name: string;
  config: string;
}

export interface NewDeviceRequest {
  router: string;
  tunnel: string;
  name: string;
  host: string;
  /** All traffic through the tunnel, not only the way home. */
  everything: boolean;
}

/** One peer the router lets in or not (remote_peers.py). */
export interface VpnAccess {
  id: string;
  name: string;
  enabled: boolean;
  /** Nothing gets through without one. */
  no_address?: boolean;
  /** Another access with the same address: only one of them works. */
  same_address_as?: string | null;
  /** null = the switch is disabled in Home Assistant. */
  switch: string | null;
  open_until: string | null;
}

export type VpnStatus = 'ok' | 'missing' | 'denied' | 'unreachable' | 'failed';

export interface VpnTunnel {
  name: string;
  /** null = unknown, the router does not answer. */
  up: boolean | null;
  /** It should run and does not; false while down = switched off. */
  problem: boolean;
  /** Administrators only: the switch entity; null = there is none. */
  switch?: string | null;
  /** Administrators only: ISO time at which it switches off by itself. */
  open_until?: string | null;
  /** Administrators only. */
  devices?: VpnDevicesInfo;
  /** Administrators only; null = the router did not say. */
  access?: VpnAccess[] | null;
  status: VpnStatus;
  /** Administrators only. */
  listen_port?: number | null;
  /** null = not known (see status). */
  peers: VpnPeer[] | null;
}

/** remote_model.py; null = not known. */
export type ServiceState = 'running' | 'problem' | 'off' | null;

export interface DdnsEntry {
  /** Name of the entry on the router. */
  name: string | null;
  /** false = this one is switched off for good. */
  enabled: boolean;
  state: ServiceState;
  reason: string | null;
  /** Epoch seconds; null = not known. */
  last_update: number | null;
  /** Does the name point at this home? null = not checked. */
  address_ok?: boolean | null;
  /** Administrators only. */
  domain?: string | null;
  ip?: string | null;
  switch?: string | null;
}

export interface Ddns {
  /** "DuckDNS" or "DynDNS". */
  name: string;
  state: ServiceState;
  reason: string | null;
  entries: DdnsEntry[];
  /** Administrators only. */
  switch?: string | null;
}

export interface VpnRouter {
  id: string;
  name: string;
  /** false = the router does not tell which interfaces are WireGuard. */
  known: boolean;
  tunnels: VpnTunnel[];
  /** null = none is set up on this router. */
  ddns: Ddns | null;
}

export interface VpnData {
  checked_at: number;
  admin: boolean;
  routers: VpnRouter[];
}

export interface VpnApi {
  load(): Promise<VpnData>;
  setSwitch: SetSwitch;
  addDevice(request: NewDeviceRequest): Promise<NewDevice>;
  removeDevice(request: { router: string; id: string }): Promise<unknown>;
}

export function createVpnApi(getHass: () => HassLike | null): VpnApi {
  return {
    load: () => panelRequest(getHass, 'GET', 'vpn'),
    setSwitch: createSetSwitch(getHass),
    addDevice: request => panelRequest(getHass, 'POST', 'vpn/devices', request),
    removeDevice: request => panelRequest(getHass, 'POST', 'vpn/devices/remove', request),
  };
}
