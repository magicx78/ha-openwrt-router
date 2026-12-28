/** DEV ONLY — invented VPN answers (?vpnmock=scenario); dropped from the production build. */
import type { Ddns, VpnAccess, VpnApi, VpnData, VpnPeer, VpnStatus } from './vpnApi';

function peer(name: string | null, ago: number | null, rx: number, tx: number, n: number, now: number): VpnPeer {
  return {
    name, rx, tx, connected: ago !== null && ago <= 180, never: ago === null,
    last_handshake: ago === null ? null : now - ago, keepalive: n % 2 ? 25 : null,
    id: `a${n - 11}`, key_hint: `Bsp${n}Key0`, endpoint: ago === null ? null : `198.51.100.${n}:51820`,
    allowed_ips: ago === null ? [] : [`192.0.2.${n}/32`],
  };
}

export const VPN_SCENARIOS = ['usual', 'idle', 'down', 'off', 'ddns', 'ddnsproblem', 'ddnswrong', 'ddnsone', 'timed', 'two', 'missing', 'denied', 'unreachable', 'none'] as const;

export function mockVpn(scenario = 'usual', admin = true): VpnData {
  const now = Math.floor(Date.now() / 1000);
  const peers = [
    peer('Handy Beispiel', 42, 184_000_000, 1_920_000_000, 11, now),
    peer('Ferienhaus', 97, 8_400_000_000, 3_100_000_000, 12, now),
    peer('Laptop', 9_800, 22_000_000, 310_000_000, 13, now),
    peer(null, null, 0, 0, 14, now),
  ];
  const wg0 = { name: 'wg0', up: true as boolean | null, problem: false, switch: 'switch.beispiel_wireguard_wg0', open_until: null as string | null,
    devices: { allowed: scenario !== 'usual', hosts: ['beispiel1.example.org'], made_here: [{ id: 'ha_vpn_00000001', name: 'Tablet Beispiel', created: now - 864_000 }] },
    access: ['Handy Beispiel', 'Ferienhaus', 'Laptop'].map((name, i) => ({
      id: `a${i}`, name, enabled: i < 2, no_address: false, same_address_as: i === 2 ? 'Ferienhaus' : null, switch: `switch.beispiel_vpn_zugang_${i}`, open_until: null as string | null,
    })) as VpnAccess[] | null,
    status: 'ok' as VpnStatus, listen_port: 51820, peers: peers as VpnPeer[] | null };
  const ddns: Ddns = {
    name: 'DuckDNS', state: 'running', reason: null, switch: 'switch.beispiel_duckdns',
    entries: ['duckdns_haus', 'duckdns_garten'].map((name, i) => ({
      name, enabled: true, switch: `switch.beispiel_duckdns_${i}`, state: 'running', reason: null, last_update: now - 5_400 * (i + 1), address_ok: true as boolean | null, domain: ['beispiel1.example.org', 'ein-ziemlich-langer-beispielname-garten.example.org'][i], ip: '198.51.100.99',
    })),
  };
  const routers = [{ id: 'gw', name: 'Hauptrouter', known: true, tunnels: [wg0], ddns: null as Ddns | null }];
  if (scenario.startsWith('ddns')) routers[0].ddns = ddns;
  if (scenario === 'ddnsproblem') {
    Object.assign(ddns, { state: 'problem', reason: 'never_accepted' });
    Object.assign(ddns.entries[1], { state: 'problem', reason: 'never_accepted', last_update: null });
    routers[0].tunnels.length = 0;
  }
  if (scenario === 'ddnswrong') {
    Object.assign(ddns, { state: 'problem', reason: 'wrong_address' });
    Object.assign(ddns.entries[0], { state: 'problem', reason: 'wrong_address', address_ok: false });
  }
  if (scenario === 'ddnsone') {
    Object.assign(ddns.entries[1], { enabled: false, state: 'off' });
    peers.splice(2, 1); // the laptop is switched off: the running tunnel does not know it
  }
  if (scenario === 'timed') wg0.open_until = new Date((now + 3_600) * 1000).toISOString();
  if (scenario === 'off') {
    Object.assign(wg0, { up: false, peers: [] });
    Object.assign(ddns, { state: 'off', entries: ddns.entries.map(e => ({ ...e, state: 'off' })) });
    routers[0].ddns = ddns;
  }
  if (scenario === 'idle') wg0.peers = peers.slice(2);
  if (scenario === 'down') Object.assign(wg0, { up: false, problem: true, peers: [] });
  if (scenario === 'missing' || scenario === 'denied') Object.assign(wg0, { status: scenario, peers: null, access: null });
  if (scenario === 'unreachable') Object.assign(wg0, { up: null, status: scenario, peers: null });
  if (scenario === 'none') routers.length = 0;
  if (scenario === 'two') {
    routers.push({
      id: 'ap', name: 'Werkstatt', known: true, ddns: null,
      tunnels: [{ ...wg0, name: 'wg_buero', listen_port: 51821, peers: peers.slice(1, 2) }],
    });
    routers.push({ id: 'old', name: 'Alter Router', known: false, tunnels: [], ddns: null });
  }
  if (admin) return { checked_at: now, admin, routers };
  return {
    checked_at: now, admin,
    routers: routers.map(r => ({
      ...r,
      ddns: r.ddns && { ...r.ddns, switch: undefined, entries: r.ddns.entries.map(({ domain: _d, ip: _i, switch: _s, ...e }) => e) },
      tunnels: r.tunnels.map(({ listen_port: _port, switch: _switch, open_until: _until, devices: _devices, access: _access, ...t }) => ({
        ...t, peers: t.peers && t.peers.map(({ id: _id, key_hint: _k, endpoint: _e, allowed_ips: _a, ...p }) => p),
      })),
    })),
  };
}

export const createMockVpnApi = (scenario: string, admin: boolean): VpnApi => ({
  load: () => Promise.resolve(mockVpn(scenario, admin)),
  setSwitch: () => (scenario === 'usual' ? Promise.reject({ translation_key: 'tunnel_in_use' }) : Promise.resolve()),
  addDevice: ({ name, host }) => Promise.resolve({
    id: 'ha_vpn_00000002', name,
    config: `[Interface]\nPrivateKey = ${'x'.repeat(43)}=\nAddress = 192.0.2.20/32\n\n[Peer]\nPublicKey = ${'y'.repeat(43)}=\nAllowedIPs = 192.0.2.0/24\nEndpoint = ${host}:51820\n`,
  }),
  removeDevice: () => Promise.resolve({}),
});
