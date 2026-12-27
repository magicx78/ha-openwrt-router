/**
 * openingsApi.ts — types and client of /api/openwrt_topology/port_openings
 * (docs/port-openings.md). Administrators only; reads, never changes a router.
 */

import { apiRequest, type HassLike } from '../api';

export type Risk = 'high' | 'medium' | 'low';

export interface OpeningDevice {
  mac: string;
  ha_name: string | null;
  hostname: string | null;
  manufacturer: string | null;
}

export interface Opening {
  id: string;
  origin: 'redirect' | 'rule' | 'zone' | 'defaults' | 'forwarding' | 'upnp';
  section: string;
  name: string;
  protocols: string[];
  /** null = every port (or a protocol without ports). */
  outside_ports: string | null;
  inside_ports: string | null;
  target: 'device' | 'router' | 'network';
  ip: string | null;
  family: 'ipv4' | 'ipv6' | 'any';
  /** Allowed senders; empty = the whole internet. */
  sources: string[];
  conditions: string[];
  expires_s: number | null;
  /** Guessed from the port number. */
  service: { kind: string; name: string } | null;
  risk: Risk;
  reasons: string[];
  device: OpeningDevice | null;
}

export interface OpeningsRouter {
  id: string;
  name: string;
  /** Unix seconds. */
  read_at: number;
  state: 'ok' | 'no_firewall' | 'no_internet_zone' | 'unreadable' | 'unreachable';
  openings: Opening[];
  // Absent when the router could not be read:
  not_shown?: number;
  zones?: string[];
  standard?: string[];
  disabled?: number;
  blocking?: number;
  includes?: string[];
  /** What is in front of the router for IPv4. */
  upstream?: 'none' | 'router' | 'cgnat' | 'unknown';
  ipv6?: boolean;
  upnp?: { state: 'absent' | 'off' | 'on'; readable: boolean; secure: boolean };
}

export interface OpeningsData {
  /** The routers with the internet line. */
  routers: OpeningsRouter[];
}

export interface OpeningsApi {
  isAdmin(): boolean;
  /** `refresh` asks the router again instead of using the kept answer. */
  load(refresh?: boolean): Promise<OpeningsData>;
}

export function createOpeningsApi(getHass: () => HassLike | null): OpeningsApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: (refresh = false) => apiRequest(getHass, 'GET', `openwrt_topology/port_openings${refresh ? '?refresh=1' : ''}`),
  };
}
