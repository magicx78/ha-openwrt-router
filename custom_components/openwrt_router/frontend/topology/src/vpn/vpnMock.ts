/** DEV ONLY — invented VPN answers (?vpnmock=scenario); dropped from the production build. */
import type { VpnApi, VpnData, VpnPeer, VpnStatus } from './vpnApi';

function peer(name: string | null, ago: number | null, rx: number, tx: number, n: number, now: number): VpnPeer {
  return {
    name, rx, tx, connected: ago !== null && ago <= 180, never: ago === null,
    last_handshake: ago === null ? null : now - ago, keepalive: n % 2 ? 25 : null,
    key_hint: `Bsp${n}Key0`, endpoint: ago === null ? null : `198.51.100.${n}:51820`,
    allowed_ips: ago === null ? [] : [`192.0.2.${n}/32`],
  };
}

export const VPN_SCENARIOS = ['usual', 'idle', 'down', 'two', 'missing', 'denied', 'unreachable', 'none'] as const;

export function mockVpn(scenario = 'usual', admin = true): VpnData {
  const now = Math.floor(Date.now() / 1000);
  const peers = [
    peer('Handy Beispiel', 42, 184_000_000, 1_920_000_000, 11, now),
    peer('Ferienhaus', 97, 8_400_000_000, 3_100_000_000, 12, now),
    peer('Laptop', 9_800, 22_000_000, 310_000_000, 13, now),
    peer(null, null, 0, 0, 14, now),
  ];
  const wg0 = { name: 'wg0', up: true as boolean | null, status: 'ok' as VpnStatus, listen_port: 51820, peers: peers as VpnPeer[] | null };
  const routers = [{ id: 'gw', name: 'Hauptrouter', known: true, tunnels: [wg0] }];
  if (scenario === 'idle') wg0.peers = peers.slice(2);
  if (scenario === 'down') Object.assign(wg0, { up: false, peers: [] });
  if (scenario === 'missing' || scenario === 'denied') Object.assign(wg0, { status: scenario, peers: null });
  if (scenario === 'unreachable') Object.assign(wg0, { up: null, status: scenario, peers: null });
  if (scenario === 'none') routers.length = 0;
  if (scenario === 'two') {
    routers.push({
      id: 'ap', name: 'Werkstatt', known: true,
      tunnels: [{ ...wg0, name: 'wg_buero', listen_port: 51821, peers: peers.slice(1, 2) }],
    });
    routers.push({ id: 'old', name: 'Alter Router', known: false, tunnels: [] });
  }
  if (admin) return { checked_at: now, admin, routers };
  return {
    checked_at: now, admin,
    routers: routers.map(r => ({
      ...r,
      tunnels: r.tunnels.map(({ listen_port: _port, ...t }) => ({
        ...t, peers: t.peers && t.peers.map(({ key_hint: _k, endpoint: _e, allowed_ips: _a, ...p }) => p),
      })),
    })),
  };
}

export const createMockVpnApi = (scenario: string, admin: boolean): VpnApi => ({
  load: () => Promise.resolve(mockVpn(scenario, admin)),
});
