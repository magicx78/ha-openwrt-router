/**
 * vpnApi.ts — types and client of GET /api/openwrt_topology/vpn (vpn_status.py).
 * The backend leaves out what only administrators may see; no answer ever
 * holds a private or preshared key.
 */

import { panelRequest, type HassLike } from '../api';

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
  key_hint?: string | null;
  endpoint?: string | null;
  allowed_ips?: string[];
}

export type VpnStatus = 'ok' | 'missing' | 'denied' | 'unreachable' | 'failed';

export interface VpnTunnel {
  name: string;
  /** null = unknown, the router does not answer. */
  up: boolean | null;
  status: VpnStatus;
  /** Administrators only. */
  listen_port?: number | null;
  /** null = not known (see status). */
  peers: VpnPeer[] | null;
}

export interface VpnRouter {
  id: string;
  name: string;
  /** false = the router does not tell which interfaces are WireGuard. */
  known: boolean;
  tunnels: VpnTunnel[];
}

export interface VpnData {
  checked_at: number;
  admin: boolean;
  routers: VpnRouter[];
}

export interface VpnApi {
  load(): Promise<VpnData>;
}

export function createVpnApi(getHass: () => HassLike | null): VpnApi {
  return { load: () => panelRequest(getHass, 'GET', 'vpn') };
}
