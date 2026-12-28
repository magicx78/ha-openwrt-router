/**
 * firewallMock.ts — an invented home for development and tests; never part of
 * the build. The data (fwFixture.json) are answers of the real evaluation
 * (fw_model.analyse); a change only turns the values the views show.
 */

import type { Change, FirewallApi, FirewallData, FirewallRouter, FirewallStatus, Op, Preview, PreviewRouter } from './firewallApi';
import { ROUTER } from './firewallApi';
import fixture from './fwFixture.json';

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

export const mockFirewall = (which: 'open' | 'safe' = 'open'): FirewallData => copy(fixture[which]) as unknown as FirewallData;

/** The views' side of one operation. */
function change(router: FirewallRouter, op: Op): void {
  if (op.op === 'access') {
    const row = router.access.find(a => a.src === op.src && a.dest === op.dest);
    if (row) row.allowed = op.allow;
    router.findings = router.findings.filter(f => !(f.src === op.src && (f.dest === op.dest || (f.dest === ROUTER && op.dest === ROUTER))) || op.allow);
  }
  if (op.op === 'enable') {
    for (const list of [router.rules ?? [], router.forwardings ?? []]) for (const x of list) if (x.key === op.key) x.enabled = op.on;
  }
  if (op.op === 'delete') {
    router.rules = (router.rules ?? []).filter(r => r.key !== op.key);
    router.forwardings = (router.forwardings ?? []).filter(f => f.key !== op.key);
  }
  if (op.op === 'policy' && op.zone) Object.assign(router.networks.find(n => n.zone === op.zone) ?? {}, op);
  if (op.op === 'rule') {
    const rule = {
      ...op.values, key: op.key ?? `new${router.rules?.length}`, dest_port: op.values.dest_port.join(', ') || null, more: [],
      owner: 'firewall' as const, target: op.values.target as string,
    };
    const rules = router.rules ?? (router.rules = []);
    const at = rules.findIndex(r => r.key === op.key);
    if (at >= 0) rules[at] = rule; else if (op.first) rules.unshift(rule); else rules.push(rule);
    if (rule.dest_ip.length > 0) router.access.find(a => a.src === rule.src && a.dest === rule.dest)?.exceptions.push(rule.key);
  }
}

function look(router: FirewallRouter, ops: Op[]): PreviewRouter {
  const row: PreviewRouter = { id: router.id, name: router.name, error: null, detail: null, changes: [], warnings: [] };
  if (router.state === 'unreachable') return { ...row, error: 'no_answer' };
  for (const op of ops) {
    if (op.op !== 'access') continue;
    if (router.networks.find(n => n.zone === op.src)?.role === 'home' && op.dest === ROUTER) return { ...row, error: 'locks_out' };
    row.changes.push({ src: op.src, dest: op.dest, allowed: op.allow });
    if (!op.allow && router.networks.find(n => n.zone === op.dest)?.role === 'internet') row.warnings.push({ code: 'internet_lost', src: op.src, dest: op.dest });
    if (op.allow && router.networks.find(n => n.zone === op.dest)?.role === 'home') row.warnings.push({ code: 'home_open', src: op.src, dest: op.dest });
  }
  return row;
}

/** scenario: open, safe, unreachable (one router silent), off, trial (a change waits), done, reverted. */
export function createMockFirewallApi(scenario = 'open', admin = true, pace = 1500): FirewallApi {
  const data = mockFirewall(scenario === 'safe' ? 'safe' : 'open');
  const now = () => Date.now() / 1000;
  let before: FirewallRouter[] | null = null;
  let planned: { routers: string[]; ops: Op[]; changes: Change[] } | null = null;
  if (scenario === 'unreachable') Object.assign(data.routers[2], { state: 'unreachable', networks: [], access: [], findings: [], rules: undefined, forwardings: undefined });
  if (scenario === 'off') Object.assign(data.routers[0], { state: 'off', findings: [{ id: 'off', kind: 'off', level: 'bad', ops: [], src: null, dest: null }] });

  const status = (): FirewallStatus => {
    const { run } = data;
    // the clock drives the run: loading, checking, waiting, going back by itself
    if (run?.state === 'running' && run.phase !== 'waiting') {
      const age = (now() - run.started_at) * 1000;
      if (age > 2 * pace) run.phase = 'waiting'; else if (age > pace) run.phase = 'checking';
    }
    if (run?.state === 'running' && run.until !== null && now() > run.until) end(false, 'not_confirmed');
    return copy({ enabled: data.enabled, now: now(), run: data.run, can_undo: data.can_undo });
  };
  const begin = (routers: string[], changes: Change[], undo: boolean, title = '') => {
    data.run = {
      id: 'run1', started_at: now(), finished_at: null, changes, title, undo, state: 'running', phase: 'applying', reason: null, until: now() + 180,
      routers: data.routers.filter(r => routers.includes(r.id)).map(r => ({ entry_id: r.id, title: r.name, state: 'tried', reason: null })),
    };
    data.can_undo = false;
  };
  const end = (keep: boolean, reason: string | null) => {
    const run = data.run!;
    Object.assign(run, { state: keep ? 'done' : 'reverted', reason, until: null, finished_at: now() });
    run.routers.forEach(r => { r.state = keep ? 'saved' : 'old'; });
    if (keep && run.undo && before) { data.routers = before; before = null; }
    else if (keep && planned) {
      before = copy(data.routers);
      for (const router of data.routers) if (planned.routers.includes(router.id)) planned.ops.forEach(op => change(router, op));
    }
    data.can_undo = keep && !run.undo;
    planned = null;
  };
  if (['trial', 'done', 'reverted'].includes(scenario)) {
    data.enabled = true;
    planned = { routers: ['gw'], ops: [{ op: 'access', src: 'guest', dest: 'lan', allow: false }], changes: [{ src: 'guest', dest: 'lan', allowed: false }] };
    begin(planned.routers, planned.changes, false);
    data.run!.phase = 'waiting';
    if (scenario !== 'trial') end(scenario === 'done', scenario === 'done' ? null : 'not_confirmed');
  }

  return {
    isAdmin: () => admin,
    load: async () => { status(); return copy({ ...data, now: now() }); },
    status: async () => status(),
    settings: async next => {
      if (next.enabled !== undefined) data.enabled = next.enabled;
      for (const [zone, role] of Object.entries(next.roles ?? {})) {
        for (const net of data.routers.flatMap(r => r.networks).filter(n => n.zone === zone)) { net.role_chosen = role !== null; if (role) net.role = role; }
      }
      return copy({ ...data, now: now() });
    },
    preview: async (routers, ops): Promise<Preview> => {
      const rows = data.routers.filter(r => routers.includes(r.id)).map(r => look(r, ops));
      const ok = rows.length > 0 && rows.every(r => r.error === null);
      planned = { routers, ops, changes: rows.flatMap(r => r.changes) };
      return { token: ok ? 'token' : null, routers: rows };
    },
    apply: async (_token, title) => { begin(planned!.routers, planned!.changes, false, title); return status(); },
    decide: async (_run, keep) => { end(keep, keep ? null : 'taken_back'); return status(); },
    undo: async () => { begin(data.run!.routers.map(r => r.entry_id), data.run!.changes.map(c => ({ ...c, allowed: !c.allowed })), true, data.run!.title); return status(); },
    dismiss: async () => { data.run = null; data.can_undo = false; return status(); },
  };
}
