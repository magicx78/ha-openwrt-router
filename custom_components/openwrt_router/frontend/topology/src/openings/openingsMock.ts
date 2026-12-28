/** openingsMock.ts — invented open ports for the dev mode and the tests. */

import { createMockEditApi } from '../portassist/assistMock';
import type { Opening, OpeningsApi, OpeningsData, OpeningsRouter } from './openingsApi';

export function mockOpening(extra: Partial<Opening> = {}): Opening {
  return {
    id: 'redirect:a', origin: 'redirect', section: 'cfg0f3837', name: 'Beispiel', protocols: ['tcp'], outside_ports: '40000',
    inside_ports: '40000', target: 'device', ip: '192.168.1.20', family: 'ipv4', sources: [], conditions: [], expires_s: null,
    service: null, risk: 'medium', reasons: ['unknown_service'], device: null, ...extra,
  };
}

export function mockRouter(extra: Partial<OpeningsRouter> = {}): OpeningsRouter {
  return {
    id: 'gw', name: 'Router Keller', read_at: Date.UTC(2026, 11, 27, 12, 0) / 1000, state: 'ok', openings: [], switches: null, not_shown: 0, zones: ['wan'],
    standard: ['Allow-DHCP-Renew', 'Allow-Ping', 'Allow-IGMP', 'Allow-DHCPv6'], disabled: 0, blocking: 0, includes: [],
    upstream: 'none', ipv6: true, ipv6_state: 'on', internet_address: { ip: '203.0.113.50', checked_at: Date.UTC(2026, 11, 27, 12, 0) / 1000 }, upnp: { state: 'absent', readable: true, secure: true }, ...extra,
  };
}

const device = (mac: string, hostname: string | null, ha_name: string | null = null) => ({ mac, hostname, ha_name, manufacturer: null });

const FULL = mockRouter({
  openings: [
    mockOpening({
      key: 'a', name: 'PC von unterwegs', outside_ports: '13389', inside_ports: '3389', service: { kind: 'remote_desktop', name: 'RDP' },
      risk: 'high', reasons: ['service'], device: device('02:00:00:00:00:20', 'beispiel-pc'),
    }),
    mockOpening({
      id: 'rule:b', origin: 'rule', name: 'Fernwartung', outside_ports: '443', inside_ports: '443', target: 'router', ip: null, family: 'any',
      service: { kind: 'web', name: 'HTTPS' }, risk: 'medium', reasons: ['service', 'router_admin', 'restricted'], sources: ['203.0.113.7'],
    }),
    mockOpening({ id: 'redirect:c', key: 'c', name: 'Alter Test', ip: '192.168.1.77' }),
    mockOpening({
      id: 'rule:d', key: 'd', origin: 'rule', name: 'WireGuard', protocols: ['udp'], outside_ports: '51820', inside_ports: '51820', target: 'router',
      ip: null, family: 'any', service: { kind: 'vpn', name: 'WireGuard' }, risk: 'low', reasons: ['service'],
    }),
    mockOpening({
      id: 'upnp:e', origin: 'upnp', section: 'udp-41000-192.168.1.30', name: 'Spiel 3074', protocols: ['udp'], outside_ports: '41000',
      inside_ports: '3074', ip: '192.168.1.30', risk: 'low', reasons: ['self_opened'], expires_s: 5400,
      device: device('02:00:00:00:00:30', 'konsole', 'Spielkonsole'),
    }),
  ],
  closed: [mockOpening({ id: 'redirect:z', key: 'z', section: 'cfg113837', name: 'Webseite', outside_ports: '80', inside_ports: '8080', ip: '192.168.1.40', service: { kind: 'web_plain', name: 'HTTP' }, reasons: ['service'], device: device('02:00:00:00:00:40', 'beispiel-nas') })],
  disabled: 1, blocking: 1, upstream: 'router', ipv6: false, ipv6_state: 'no_answer', upnp: { state: 'on', readable: true, secure: true },
  switches: [
    { origin: 'redirect', key: 'a', section: 'a', name: 'PC von unterwegs', enabled: true, silent: false, switch: 'switch.beispiel_pc' },
    { origin: 'redirect', key: 'c', section: 'c', name: 'Alter Test', enabled: true, silent: true, switch: 'switch.beispiel_test' },
    { origin: 'redirect', key: 'z', section: 'z', name: 'Webseite', enabled: false, silent: false, switch: 'switch.beispiel_web' },
    { origin: 'rule', key: 'd', section: 'd', name: 'WireGuard', enabled: true, silent: false, switch: null },
  ],
});

const SCENARIOS: Record<string, OpeningsData> = {
  default: { routers: [FULL] },
  none: { routers: [mockRouter()] },
  low: { routers: [mockRouter({ openings: FULL.openings.filter(o => o.risk === 'low'), upnp: FULL.upnp })] },
  unreadable: { routers: [{ id: 'gw', name: 'Router Keller', read_at: mockRouter().read_at, state: 'unreadable', openings: [], switches: null }] },
  nogateway: { routers: [] },
};

export function createMockOpeningsApi(scenario: string, isAdmin: boolean): OpeningsApi {
  // "edit" and "edit-<case>": the assistant with an invented router (portassist/assistMock.ts)
  if (!scenario.startsWith('edit')) {
    return { isAdmin: () => isAdmin, load: async () => SCENARIOS[scenario] ?? SCENARIOS.default, setSwitch: async () => {} };
  }
  const data = structuredClone(SCENARIOS.default);
  const [router] = data.routers;
  const switches = router.switches!;
  switches.forEach(s => { s.group = null; s.form = s.origin === 'redirect' ? { ip: '192.168.1.40', protocols: ['tcp'], outside: '40000', inside: '40000', source: '' } : null; });
  const edit = createMockEditApi(scenario.slice(5), switches);
  const known = new Set(switches.map(s => s.key));
  return {
    isAdmin: () => isAdmin, setSwitch: async (entity, on) => { switches.forEach(s => { if (s.switch === entity) s.enabled = on; }); }, edit,
    load: async () => {
      const now = structuredClone(data);
      const kept = (o: Opening) => !o.key || !known.has(o.key) || switches.some(s => s.key === o.key);
      const made = switches.filter(s => !known.has(s.key)).map(s => mockOpening({
        id: `redirect:${s.key}`, key: s.key, section: s.section, name: s.name, protocols: s.form!.protocols, outside_ports: s.form!.outside, inside_ports: s.form!.inside, ip: s.form!.ip,
      }));
      Object.assign(now.routers[0], { openings: [...router.openings.filter(kept), ...made], closed: router.closed?.filter(kept) });
      if (scenario === 'edit-ask' && !(await edit.info()).routers[0].allowed) now.routers[0].switches = null;
      return now;
    },
  };
}
