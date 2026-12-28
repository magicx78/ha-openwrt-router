/** assistMock.ts — an invented router for the dev mode and the tests: it remembers what was made and removed. */

import type { PortSwitch } from '../openings/openingsApi';
import type { CheckResult, Draft, EditApi, EditInfo } from './assistApi';

export function mockInfo(extra: Partial<EditInfo> = {}): EditInfo {
  const device = (ip: string, hostname: string, ha_name: string | null = null) => ({ ip, mac: `02:00:00:00:00:${ip.split('.')[3].padStart(2, '0')}`, hostname, ha_name, manufacturer: null });
  return {
    home_assistant: { ip: '192.168.1.10', port: 8123, https: false, cloud: false },
    devices: [
      device('192.168.1.10', 'homeassistant'), { ...device('192.168.1.20', 'beispiel-pc'), mac: '00:11:22:00:00:08' /* also in dhcpMock.ts */ }, device('192.168.1.30', 'konsole', 'Spielkonsole'),
      device('192.168.1.40', 'beispiel-nas', 'NAS im Keller'), device('192.168.1.51', 'kamera-tuer', 'Kamera Haustür'), device('192.168.1.52', 'tv', 'Fernseher'),
      device('192.168.1.53', 'drucker'), device('192.168.1.54', 'tablet', 'Tablet Küche'), device('192.168.1.55', 'laptop'), device('192.168.1.56', 'handy', 'Handy Beispiel'),
    ],
    routers: [{ id: 'gw', name: 'Router Keller', allowed: true, vpn: true, hosts: ['beispiel.duckdns.org'], removed: [] }],
    ...extra,
  };
}

export function mockCheck(extra: Partial<CheckResult> = {}): CheckResult {
  return { conflicts: [], free_port: null, fixed_address: { state: 'unknown', ip: null }, answers: true, upstream: 'router', wan_ip: '192.168.178.20', ...extra };
}

const pause = () => new Promise(done => setTimeout(done, 500));

/** `scenario`: ask (not allowed yet), taken, cgnat, cloud, silent, fixed. */
export function createMockEditApi(scenario: string, switches: PortSwitch[]): EditApi {
  const info = mockInfo();
  const [router] = info.routers;
  if (scenario === 'ask') router.allowed = false;
  if (scenario === 'cloud') info.home_assistant.cloud = true;
  const kept = new Map<string, PortSwitch[]>();
  let count = 0;
  const lineOf = (draft: Draft, i: number, group: string): PortSwitch => {
    const [p] = [draft.parts[i]];
    const name = draft.parts.length > 1 ? `${draft.name} ${p.outside} ${p.protocols.join('/').toUpperCase()}` : draft.name;
    return {
      key: `${group}_${i}`, origin: 'redirect', section: `${group}_${i}`, name, enabled: true, silent: false, switch: `switch.${group}_${i}`, group,
      form: { ip: draft.ip, protocols: p.protocols, outside: p.outside, inside: p.inside ?? p.outside, source: draft.source ?? '' },
    };
  };
  return {
    info: async () => structuredClone(info),
    check: async (_router, draft) => {
      await pause();
      const busy = scenario === 'taken' && draft.parts[0].outside === '8123';
      return mockCheck({
        ...(busy ? { conflicts: [{ name: 'Altes Smart Home', origin: 'redirect', enabled: true, ports: '8123' }], free_port: 8124 } : {}),
        ...(scenario === 'cgnat' ? { upstream: 'cgnat' as const } : {}), ...(scenario === 'silent' ? { answers: false } : {}),
        ...(scenario === 'changes' ? { fixed_address: { state: 'changes' as const, ip: draft.ip } } : {}),
        ...(scenario === 'fixed' ? { fixed_address: { state: 'fixed' as const, ip: draft.ip }, upstream: 'none' as const, wan_ip: '203.0.113.20' } : {}),
      });
    },
    create: async (_router, draft, hours) => {
      await pause();
      const group = `ha_port_${String(++count).padStart(8, '0')}`;
      const until = hours === null ? null : new Date(Date.now() + hours * 3_600_000).toISOString();
      draft.parts.forEach((_, i) => switches.push({ ...lineOf(draft, i, group), open_until: until }));
    },
    change: async (_router, section, draft) => {
      await pause();
      const i = switches.findIndex(s => s.section === section);
      if (i >= 0) switches[i] = { ...switches[i], name: draft.name, form: lineOf(draft, 0, section).form };
    },
    remove: async (_router, sections, name) => {
      await pause();
      const id = `r${++count}`;
      kept.set(id, switches.filter(s => sections.includes(s.section)));
      for (const s of sections) switches.splice(switches.findIndex(x => x.section === s), 1);
      router.removed.unshift({ id, name, at: Math.round(Date.now() / 1000) });
    },
    restore: async (_router, id) => {
      await pause();
      switches.push(...(kept.get(id) ?? []));
      router.removed = router.removed.filter(r => r.id !== id);
    },
    allow: async () => { await pause(); router.allowed = true; },
  };
}
