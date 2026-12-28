/**
 * openingsApi.ts — types and client of /api/openwrt_topology/port_openings
 * (docs/port-openings.md). Administrators only. Reading changes nothing; an
 * existing port forward is switched through its entity (docs/remote-access.md).
 */

import { apiRequest, type HassLike } from '../api';
import { createEditApi, type EditApi } from '../portassist/assistApi';
import { createSetSwitch, type SetSwitch } from '../remote/switchApi';

export type Risk = 'high' | 'medium' | 'low';

export interface OpeningDevice {
  mac: string;
  ha_name: string | null;
  hostname: string | null;
  manufacturer: string | null;
}

export interface Opening {
  id: string;
  /** The same as in PortSwitch; absent for what is no port forward. */
  key?: string;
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

/** One port forward that can be switched, also when it is off. */
export interface PortSwitch {
  key: string;
  origin: 'redirect' | 'rule';
  section: string;
  name: string;
  enabled: boolean;
  /** The service behind it answered before and is silent now. */
  silent: boolean;
  /** The switch entity; null = disabled in Home Assistant. */
  switch: string | null;
  /** ISO time at which it closes by itself; null = stays as it is. */
  open_until?: string | null;
  /** Made in the panel; the same for all parts of one access. null = made elsewhere. */
  group?: string | null;
  /** Its settings for the form; null = too special to change here. */
  form?: { ip: string; protocols: string[]; outside: string; inside: string; source: string } | null;
}

export interface OpeningsRouter {
  id: string;
  name: string;
  /** Unix seconds. */
  read_at: number;
  state: 'ok' | 'no_firewall' | 'no_internet_zone' | 'unreadable' | 'unreachable';
  openings: Opening[];
  /** Port forwards that are switched off. */
  closed?: Opening[];
  /** null = the option "Portfreigaben schalten, anlegen und löschen" is off for this router. */
  switches: PortSwitch[] | null;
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
  /** How far IPv6 gets (port_openings.ipv6_state). */
  ipv6_state?: 'on' | 'router_only' | 'no_answer' | 'not_set' | 'off' | 'unknown';
  /** Address of the line; null = not known. Unix seconds. */
  internet_address?: { ip: string; checked_at: number } | null;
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
  setSwitch: SetSwitch;
  /** Make, change and remove; absent = nothing of it is offered. */
  edit?: EditApi;
}

export function createOpeningsApi(getHass: () => HassLike | null): OpeningsApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: (refresh = false) => apiRequest(getHass, 'GET', `openwrt_topology/port_openings${refresh ? '?refresh=1' : ''}`),
    setSwitch: createSetSwitch(getHass),
    edit: createEditApi(getHass),
  };
}
