/** changeMock.ts — DEV ONLY: invented changes (?changesmock[=empty|inuse]). */

import { TopologyFetchError } from '../api';
import type { ChangeApi, ChangeRow } from './changeApi';

const NOW = Date.now() / 1000;

export function mockChange(id: string, more: Partial<ChangeRow>): ChangeRow {
  return {
    id, ts: NOW - 600, action: more.kind ?? 'wifi.disable', kind: 'wifi', name: 'Beispiel-Gast', before: true, after: false, detail: {},
    bands: [], routers: ['Gateway'], refs: [`ref_${id}`], origin: 'user', user: 'Erika', ok: true, status: 'undoable', confirm: false,
    undo_of: null, undone_at: null, redo: null, redo_confirm: false, ...more,
  };
}

export function mockChanges(): ChangeRow[] {
  return [
    mockChange('a', { action: 'wifi.disable', bands: ['2.4g', '5g'], routers: ['AP Keller', 'AP Dach', 'Gateway'] }),
    mockChange('b', { kind: 'port', action: 'port.close', name: 'Kamera Hof', ts: NOW - 4000, confirm: true }),
    mockChange('c', { kind: 'tunnel', action: 'tunnel.up', name: 'WireGuard wg0', before: false, after: true, ts: NOW - 5000, confirm: true }),
    mockChange('d', { kind: 'wifi.password', action: 'wifi.password', name: 'Beispiel-Heim', before: null, after: null, status: 'final', ts: NOW - 90_000, routers: ['AP Dach', 'AP Keller', 'Gateway'] }),
    mockChange('p', { kind: 'port.rule', action: 'port.add', name: 'Home Assistant', before: null, after: { ha_port_0a0b0c0d_0: { kind: 'redirect' } }, ts: NOW - 6000, confirm: true }),
    mockChange('e', { kind: 'dhcp.fixed', action: 'dhcp.change', name: 'Drucker Büro', before: null, after: { ip: '192.0.2.20' }, ts: NOW - 95_000, confirm: true }),
    mockChange('f', { kind: 'service', action: 'service.stop', name: 'adblock', status: 'changed', origin: 'automation', user: null, ts: NOW - 180_000 }),
    mockChange('g', { kind: 'router.reboot', action: 'router.reboot', name: 'system', before: null, after: null, status: 'final', routers: ['AP Dach'], ts: NOW - 260_000 }),
    mockChange('h', { kind: 'internet', action: 'internet.pause', name: 'Tablet Kind', status: 'superseded', ts: NOW - 270_000 }),
    mockChange('i', { origin: 'night_rest', user: null, ts: NOW - 30_000, routers: ['AP Dach', 'Gateway'] }),
    mockChange('j', { kind: 'wifi.channel', action: 'wifi.channel', name: '', before: 1, after: 11, bands: ['2.4g'], origin: 'tuning', user: null, confirm: true, ts: NOW - 20_000 }),
  ].sort((x, y) => y.ts - x.ts);
}

export function createMockChangeApi(scenario = 'default'): ChangeApi {
  let rows = scenario === 'empty' ? [] : mockChanges();
  let taps = 0;
  return {
    load: async () => rows,
    undo: async (id, confirmed) => {
      const old = rows.find(r => r.id === id)!;
      if (old.confirm && !confirmed) throw new TopologyFetchError('HTTP 409', 409, 'confirm_required');
      if (scenario === 'inuse' && old.kind === 'tunnel' && ++taps === 1) throw new TopologyFetchError('HTTP 409', 409, 'tunnel_in_use');
      const ts = Date.now() / 1000;
      const undo = mockChange(`${id}'`, { ...old, id: `${id}'`, ts, before: old.after, after: old.before, undo_of: id, status: 'undoable', redo: null, undone_at: null, confirm: old.after === false });
      rows = [undo, ...rows.map(r => (r.id === id ? { ...r, status: 'back' as const, undone_at: ts, redo: undo.id }
        : r.id === old.undo_of ? { ...r, status: 'undoable' as const, undone_at: null, redo: null } : r))];
      return rows;
    },
  };
}
