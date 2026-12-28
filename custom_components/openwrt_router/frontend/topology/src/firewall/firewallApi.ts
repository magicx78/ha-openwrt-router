/**
 * firewallApi.ts — types and client of /api/openwrt_router/firewall
 * (docs/firewall.md). Administrators only. A change is previewed, tried for
 * three minutes and only saved when the person confirms it.
 */

import { apiRequest, type HassLike } from '../api';

export type Role = 'internet' | 'home' | 'guest' | 'iot' | 'separate' | 'vpn' | 'unknown';
export type Verdict = 'ACCEPT' | 'REJECT' | 'DROP';
/** The router itself, where a network could stand. */
export const ROUTER = 'router';

export interface Network {
  zone: string;
  key: string;
  role: Role;
  role_chosen: boolean;
  interfaces: string[];
  devices: string[];
  addresses: string[];
  /** Used on this router (has an address there). */
  live: boolean;
  input: Verdict;
  output: Verdict;
  forward: Verdict;
  masq: boolean;
}

export interface Access {
  src: string;
  dest: string;
  allowed: boolean;
  /** Keys of rules that decide a part differently. */
  exceptions: string[];
  /** The rule or forwarding that decides; null = the policy. */
  by: string | null;
  needs_met: boolean;
}

export interface Rule {
  key: string;
  name: string;
  enabled: boolean;
  src: string | null;
  dest: string | null;
  target: string;
  proto: string[];
  src_ip: string[];
  src_mac: string[];
  dest_ip: string[];
  dest_port: string | null;
  family: 'any' | 'ipv4' | 'ipv6';
  weekdays: string[];
  start_time: string | null;
  stop_time: string | null;
  more: string[];
  owner: 'firewall' | 'ports' | 'standard';
}

export interface Forwarding {
  key: string;
  src: string;
  dest: string;
  enabled: boolean;
  family: 'any' | 'ipv4' | 'ipv6';
}

export interface Finding {
  id: string;
  kind: string;
  level: 'bad' | 'warn' | 'hint';
  ops: Op[];
  src: string | null;
  dest: string | null;
  net?: string;
}

export interface FirewallRouter {
  id: string;
  name: string;
  gateway: boolean;
  /** Unix seconds. */
  read_at: number;
  state: 'ok' | 'off' | 'none' | 'unreadable' | 'unreachable';
  networks: Network[];
  access: Access[];
  findings: Finding[];
  // Absent when the router could not be read:
  internet_live?: boolean;
  rules?: Rule[];
  forwardings?: Forwarding[];
  defaults?: { input: Verdict; output: Verdict; forward: Verdict };
  port_forwards?: number;
  includes?: string[];
  unassigned?: string[];
}

export type RuleValues = Pick<Rule, 'name' | 'src' | 'dest' | 'proto' | 'src_ip' | 'src_mac' | 'dest_ip' | 'family' | 'weekdays' | 'start_time' | 'stop_time' | 'enabled'>
  & { target: Verdict; dest_port: string[] };

export type Op =
  | { op: 'access'; src: string; dest: string; allow: boolean }
  | { op: 'basics'; src: string }
  | { op: 'shield'; src: string; dest: string; net: string }
  | { op: 'policy'; zone: string | null; input?: Verdict; output?: Verdict; forward?: Verdict }
  | { op: 'enable'; key: string; on: boolean }
  | { op: 'delete'; key: string }
  | { op: 'move'; key: string; to: 'up' | 'down' }
  | { op: 'rule'; key?: string; first?: boolean; values: RuleValues };

export interface Change { src: string; dest: string; allowed: boolean; router?: string }

export interface PreviewRouter {
  id: string;
  name: string;
  error: string | null;
  detail: string | null;
  changes: Change[];
  warnings: Array<{ code: string; src: string | null; dest: string | null }>;
}

export interface Preview {
  /** null = nothing can be started. */
  token: string | null;
  routers: PreviewRouter[];
}

export interface RunRouter {
  entry_id: string;
  title: string;
  state: 'waiting' | 'tried' | 'saved' | 'old' | 'unclear' | 'error';
  reason: string | null;
}

export interface FirewallRun {
  id: string;
  started_at: number;
  finished_at: number | null;
  routers: RunRouter[];
  changes: Change[];
  /** What the person asked for; '' for a change of an older version. */
  title: string;
  undo: boolean;
  state: 'running' | 'done' | 'failed' | 'reverted' | 'mixed' | 'interrupted';
  phase: 'applying' | 'checking' | 'waiting' | 'saving' | 'going_back';
  reason: string | null;
  /** Unix seconds: until then the routers go back by themselves. */
  until: number | null;
}

export interface FirewallStatus {
  enabled: boolean;
  /** The clock of Home Assistant, for the countdown. */
  now: number;
  run: FirewallRun | null;
  can_undo: boolean;
}

export interface KnownDevice { ip: string; mac: string; name: string | null }

export interface FirewallData extends FirewallStatus {
  roles: Record<string, Role>;
  routers: FirewallRouter[];
  differences: Array<{ src: string; dest: string; answers: Record<string, boolean> }>;
  devices: KnownDevice[];
}

export interface FirewallApi {
  isAdmin(): boolean;
  load(refresh?: boolean): Promise<FirewallData>;
  status(): Promise<FirewallStatus>;
  settings(change: { enabled?: boolean; roles?: Record<string, Role | null> }): Promise<FirewallData>;
  preview(routers: string[], ops: Op[]): Promise<Preview>;
  apply(token: string, title: string): Promise<FirewallStatus>;
  decide(run: string, keep: boolean): Promise<FirewallStatus>;
  undo(): Promise<FirewallStatus>;
  dismiss(): Promise<FirewallStatus>;
}

const PATH = 'openwrt_router/firewall';

export function createFirewallApi(getHass: () => HassLike | null): FirewallApi {
  const post = <T>(what: string, body: object) => apiRequest<T>(getHass, 'POST', `${PATH}/${what}`, body);
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    load: (refresh = false) => apiRequest(getHass, 'GET', refresh ? `${PATH}?refresh=1` : PATH),
    status: () => apiRequest(getHass, 'GET', `${PATH}?status=1`),
    settings: change => post('settings', change),
    preview: (routers, ops) => post('preview', { routers, ops }),
    apply: (token, title) => post('apply', { token, title }),
    decide: (run, keep) => post('decide', { run, keep }),
    undo: () => post('undo', {}),
    dismiss: () => post('dismiss', {}),
  };
}
