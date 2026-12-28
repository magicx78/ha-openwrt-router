/**
 * dhcpApi.ts — types and client of /api/openwrt_router/dhcp (docs/dhcp.md).
 * Administrators only.
 */

import { apiRequest, type HassLike } from '../api';

export type DeviceKind = 'fixed' | 'lease' | 'self' | 'unsure' | 'router';

export interface DhcpDevice {
  mac: string;
  ip: string | null;
  kind: DeviceKind;
  name: string | null;
  /** What the device calls itself. */
  hostname: string | null;
  manufacturer: string | null;
  /** The address the router keeps for it; it may still have another one. */
  reserved: string | null;
  /** false: kept in a file this page does not write. */
  changeable: boolean;
  router: string | null;
  host_name: string | null;
  hostid: string | null;
  expires: number | null;
  private_mac: boolean;
}

export interface DhcpNet {
  router: string;
  title: string;
  gateway: boolean;
  interface: string;
  address: string;
  proto: string;
  /** Set up to hand out addresses … */
  active: boolean;
  /** … and really does. */
  serves: boolean;
  paused: boolean;
  first: string;
  last: string;
  size: number;
  used: number;
  lease_time: string;
  dns: string[];
  gateway_option: string | null;
  options: string[];
  ra: string;
  dhcpv6: string;
  prefixes: string[];
  leases6: number;
  /** false: this router has no SSH access. */
  changeable: boolean;
}

export type DhcpChange =
  | { kind: 'reserve'; router?: string; interface?: string; mac: string; ip?: string; name?: string; hostid?: string }
  | { kind: 'release'; router?: string; mac?: string; section?: string }
  | {
    kind: 'pool'; router: string; interface: string; first?: string; last?: string; lease_time?: string;
    dns?: string[]; gateway?: string; options?: string[]; ra?: string; dhcpv6?: string;
  }
  | { kind: 'server'; router: string; interface: string; on: boolean };

export type Tone = 'bad' | 'warn' | 'info';

export interface Finding {
  kind: string;
  tone: Tone;
  data: Record<string, unknown>;
  /** A ready change that solves it. */
  fix: DhcpChange | null;
}

export interface DhcpNetwork {
  id: string;
  interface: string;
  subnet: string;
  /** The routers have seen each other in it. */
  sure: boolean;
  /** Entry that hands out the addresses. */
  router: string | null;
  served: boolean;
  routers: DhcpNet[];
  devices: DhcpDevice[];
  findings: Finding[];
}

export type Line = [what: string, before: string | null, after: string | null];

export type RunPhase = 'checking' | 'applying' | 'verifying' | 'saving' | 'going_back';

export interface DhcpRun {
  entry_id: string;
  title: string;
  kind: string;
  key: string;
  lines: Line[];
  started_at: number;
  finished_at: number | null;
  state: 'running' | 'done' | 'failed' | 'reverted' | 'unclear' | 'interrupted';
  phase: RunPhase;
  reason: string | null;
  asked_through: string | null;
  undone: boolean;
  can_undo: boolean;
}

export interface OutsideHost {
  router: string;
  title: string;
  section: string;
  ip: string;
  name: string | null;
  macs: string[];
}

export interface DhcpState {
  /** The delivery latch: false = nothing can be changed yet. */
  released: boolean;
  /** "Änderungen erlauben" is on. */
  enabled: boolean;
  networks: DhcpNetwork[];
  outside: OutsideHost[];
  routers: Array<{ router: string; title: string; state: 'ok' | 'limited' | 'unreachable' | 'unreadable' }>;
  read_at: number | null;
  searched_at: number | null;
  run: DhcpRun | null;
}

export interface Warning {
  code: string;
  count?: number;
  from?: string;
  to?: string;
}

export interface DhcpPreview {
  router: string;
  title: string;
  lines: Line[];
  warnings: Warning[];
  /** Needs a second yes. */
  confirm: boolean;
  /** Built, but not released yet: it can only be looked at. */
  locked: boolean;
  hash: string;
}

export interface DhcpApi {
  isAdmin(): boolean;
  load(refresh?: boolean): Promise<DhcpState>;
  preview(change: DhcpChange): Promise<DhcpPreview>;
  change(change: DhcpChange, hash: string, confirmed: boolean): Promise<DhcpState>;
  undo(): Promise<DhcpState>;
  /** Asks every network who hands out addresses; takes some seconds. */
  search(): Promise<DhcpState>;
  setEnabled(enabled: boolean): Promise<DhcpState>;
  dismiss(): Promise<DhcpState>;
}

const PATH = 'openwrt_router/dhcp';

export function createDhcpApi(getHass: () => HassLike | null): DhcpApi {
  const post = <T,>(route: string, body: unknown = {}) => apiRequest<T>(getHass, 'POST', `${PATH}/${route}`, body);
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: refresh => apiRequest(getHass, 'GET', refresh ? `${PATH}?refresh=1` : PATH),
    preview: change => post('preview', { change }),
    change: (change, hash, confirmed) => post('change', { change, hash, confirmed }),
    undo: () => post('undo'),
    search: () => post('search'),
    setEnabled: enabled => post('settings', { enabled }),
    dismiss: () => post('dismiss'),
  };
}
