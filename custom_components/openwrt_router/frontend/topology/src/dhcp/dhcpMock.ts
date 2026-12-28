/** dhcpMock.ts — invented routers for the dev page (?dhcpmock[=locked|off|two|full|fail]) and the tests. */

import { TopologyFetchError } from '../api';
import type { DhcpApi, DhcpChange, DhcpDevice, DhcpNet, DhcpNetwork, DhcpPreview, DhcpRun, DhcpState, Line, RunPhase } from './dhcpApi';

const device = (n: number, name: string | null, more: Partial<DhcpDevice> = {}): DhcpDevice => ({
  mac: `00:11:22:00:00:0${n}`, ip: `192.0.2.${110 + n}`, kind: 'lease', name, hostname: name, manufacturer: null, reserved: null, changeable: true,
  router: null, host_name: null, hostid: null, expires: null, private_mac: false, ...more,
});

const net = (more: Partial<DhcpNet>): DhcpNet => ({
  router: 'e1', title: 'Router Flur', gateway: true, interface: 'lan', address: '192.0.2.1', proto: 'static', active: true, serves: true, paused: false,
  first: '192.0.2.100', last: '192.0.2.249', size: 150, used: 6, lease_time: '12h', dns: [], gateway_option: null, options: [], ra: 'server',
  dhcpv6: 'server', prefixes: ['fd00:1::/60'], leases6: 3, changeable: true, ...more,
});

const silent = { active: false, serves: false, gateway: false } as const;

export const MOCK_DHCP: DhcpState = {
  released: true,
  enabled: true,
  networks: [
    {
      id: '192.0.2.0-e1', interface: 'lan', subnet: '192.0.2.0/24', sure: true, router: 'e1', served: true, findings: [],
      routers: [
        net({}),
        net({ router: 'e2', title: 'Router Dachboden', address: '192.0.2.2', ...silent }),
        net({ router: 'e3', title: 'Router Keller', address: '192.0.2.3', ...silent, proto: 'dhcp' }),
      ],
      devices: [
        device(1, 'Router Dachboden', { kind: 'router', ip: '192.0.2.2' }),
        device(2, 'Drucker', { kind: 'fixed', reserved: '192.0.2.112', router: 'e1', host_name: 'drucker' }),
        device(3, 'Annas Handy', { mac: '02:11:22:00:00:03', private_mac: true }),
        device(4, 'Fernseher Wohnzimmer', { kind: 'fixed', reserved: '192.0.2.40', router: 'e1' }),
        device(5, null, { manufacturer: 'Beispiel GmbH' }),
        device(6, 'Heizung', { kind: 'self', ip: '192.0.2.20' }),
        device(7, 'Tablet Küche'),
        device(8, 'Laptop Büro'),
        device(9, 'Türklingel'),
      ],
    },
    {
      id: '198.51.100.0-e1', interface: 'guest', subnet: '198.51.100.0/24', sure: true, router: 'e1', served: true, findings: [],
      routers: [net({ interface: 'guest', address: '198.51.100.1', first: '198.51.100.100', last: '198.51.100.249', used: 1, lease_time: '1h', ra: 'disabled', dhcpv6: 'disabled', prefixes: [], leases6: 0 })],
      devices: [device(1, 'Handy von Besuch', { mac: '02:11:22:00:01:01', ip: '198.51.100.101', private_mac: true })],
    },
  ],
  outside: [{ router: 'e1', title: 'Router Flur', section: 'old', ip: '203.0.113.9', name: 'alter-server', macs: ['00:11:22:00:09:09'] }],
  routers: [
    { router: 'e1', title: 'Router Flur', state: 'ok' },
    { router: 'e2', title: 'Router Dachboden', state: 'ok' },
    { router: 'e3', title: 'Router Keller', state: 'limited' },
  ],
  read_at: 1_700_000_000,
  searched_at: null,
  run: null,
};

export const mockRun = (more: Partial<DhcpRun> = {}): DhcpRun => ({
  entry_id: 'e1', title: 'Router Flur', kind: 'reserve', key: '00:11:22:00:00:07', lines: [['address', null, '192.0.2.117']], started_at: 0,
  finished_at: null, state: 'running', phase: 'checking', reason: null, asked_through: null, undone: false, can_undo: false, ...more,
});

const ORDER: RunPhase[] = ['checking', 'applying', 'verifying', 'saving'];

function scene(name: string): DhcpState {
  const state = structuredClone(MOCK_DHCP);
  const lan = state.networks[0];
  if (name === 'locked') Object.assign(state, { released: false, enabled: false });
  if (name === 'off') state.enabled = false;
  if (name === 'two') {
    Object.assign(lan.routers[1], { active: true, serves: true });
    lan.findings = [{
      kind: 'two_servers', tone: 'bad', data: { routers: ['Router Flur', 'Router Dachboden'], sure: true },
      fix: { kind: 'server', router: 'e2', interface: 'lan', on: false },
    }];
  }
  if (name === 'full') {
    Object.assign(lan.routers[0], { size: 8, used: 7, last: '192.0.2.107' });
    lan.findings = [{
      kind: 'nearly_full', tone: 'warn', data: { used: 7, size: 8, router: 'Router Flur' },
      fix: { kind: 'pool', router: 'e1', interface: 'lan', first: '192.0.2.100', last: '192.0.2.249' },
    }];
  }
  return state;
}

/** Plays a change in steps of ``pace`` ms; knows only the simplest rules. */
export function createMockDhcpApi(scenario = 'default', pace = 900, isAdmin = true): DhcpApi {
  const state = scene(scenario);
  const answer = async () => structuredClone(state);
  let last: DhcpNetwork[] = [];

  const find = (mac = '') => state.networks.flatMap(n => n.devices).find(d => d.mac === mac.toUpperCase());

  const preview = (change: DhcpChange): DhcpPreview => {
    const target = 'router' in change && change.router ? change.router : 'e1';
    const lines: Line[] = [];
    const warnings: DhcpPreview['warnings'] = [];
    let confirm = false;
    if (change.kind === 'reserve' || change.kind === 'release') {
      const d = find(change.mac);
      const ip = change.kind === 'reserve' ? change.ip ?? d?.ip ?? null : null;
      if (ip !== null && !/^\d+\.\d+\.\d+\.\d+$/.test(ip)) throw new TopologyFetchError('HTTP 409', 409, 'bad_address');
      lines.push(['address', d?.reserved ?? (change.kind === 'release' ? '203.0.113.9' : null), ip]);
      if (change.kind === 'reserve' && d?.private_mac) warnings.push({ code: 'private_mac' });
      if (ip && d?.ip && ip !== d.ip) warnings.push({ code: 'new_address', from: d.ip, to: ip });
    } else if (change.kind === 'server') {
      lines.push(['server', change.on ? 'off' : 'on', change.on ? 'on' : 'off']);
      confirm = !change.on && change.router === 'e1';
      if (confirm) warnings.push({ code: 'last_server' });
    } else {
      const r = state.networks.flatMap(n => n.routers).find(n => n.router === change.router && n.interface === change.interface)!;
      if (change.first) lines.push(['range', `${r.first} – ${r.last}`, `${change.first} – ${change.last}`]);
      if (change.lease_time) lines.push(['lease_time', r.lease_time, change.lease_time]);
      if (change.dns) lines.push(['dns', r.dns.join(', ') || null, change.dns.join(', ') || null]);
    }
    return { router: target, title: state.routers.find(r => r.router === target)?.title ?? '', lines, warnings, confirm, locked: scenario === 'locked' || !('mac' in change), hash: '0'.repeat(32) };
  };

  const settle = (change: DhcpChange) => {
    if (change.kind === 'reserve' || change.kind === 'release') {
      state.outside = change.kind === 'release' && 'section' in change ? [] : state.outside;
      const d = find(change.mac);
      if (d) Object.assign(d, change.kind === 'reserve' ? { reserved: change.ip ?? d.ip, kind: 'fixed' } : { reserved: null, kind: 'lease' });
      return;
    }
    const r = state.networks.flatMap(n => n.routers).find(n => n.router === change.router && n.interface === change.interface)!;
    if (change.kind === 'server') Object.assign(r, { active: change.on, serves: change.on });
    else Object.assign(r, { ...change, kind: undefined }, change.first ? { size: 150 } : {});
    state.networks[0].findings = [];
  };

  const play = (after: () => void) => {
    const run = state.run!;
    if (run.phase === 'going_back') { Object.assign(run, { state: 'reverted', finished_at: Date.now() / 1000 }); return; }
    if (run.phase === 'verifying' && scenario === 'fail') Object.assign(run, { phase: 'going_back', reason: 'no_address' });
    else if (run.phase === 'saving') {
      after();
      Object.assign(run, { state: 'done', finished_at: Date.now() / 1000, can_undo: run.kind !== 'undo' });
      return;
    } else run.phase = ORDER[ORDER.indexOf(run.phase) + 1];
    setTimeout(() => play(after), pace);
  };

  return {
    isAdmin: () => isAdmin,
    load: answer,
    preview: async change => preview(change),
    change: async change => {
      const look = preview(change);
      last = structuredClone(state.networks);
      const key = 'mac' in change && change.mac ? change.mac : 'lan';
      state.run = mockRun({ entry_id: look.router, title: look.title, kind: change.kind, key, lines: look.lines });
      setTimeout(() => play(() => settle(change)), pace);
      return answer();
    },
    undo: async () => {
      const { lines, title, key } = state.run!;
      state.run = mockRun({ kind: 'undo', title, key, lines: lines.map(([w, a, b]) => [w, b, a]) });
      setTimeout(() => play(() => { state.networks = last; }), pace);
      return answer();
    },
    search: async () => {
      await new Promise(done => { setTimeout(done, pace); });
      state.searched_at = Date.now() / 1000;
      return answer();
    },
    setEnabled: async enabled => { state.enabled = enabled; return answer(); },
    dismiss: async () => { state.run = null; return answer(); },
  };
}
