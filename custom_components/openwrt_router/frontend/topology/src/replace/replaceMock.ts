/** replaceMock.ts — invented routers for the dev page (?replacemock[=locked|fail|unclear|ap|none]) and the tests. */

import { TopologyFetchError } from '../api';
import type { ReplaceApi, ReplacePhase, ReplacePlan, ReplaceRun, ReplaceState } from './replaceApi';

export const MOCK_REPLACE: ReplaceState = {
  released: true,
  routers: [
    { entry_id: 'e1', title: 'Router Flur', online: false, backup: 'ready', backup_at: '2026-12-21T04:00:00+00:00', model: 'Linksys E8450' },
    { entry_id: 'e2', title: 'Router Dachboden', online: true, backup: 'ready', backup_at: '2026-12-27T04:00:00+00:00', model: 'Cudy WR3000' },
    { entry_id: 'e3', title: 'Router Keller', online: true, backup: 'none', backup_at: null, model: null },
    { entry_id: 'e4', title: 'Neuer Router', online: true, backup: 'none', backup_at: null, model: null },
  ],
  run: null,
};

export const MOCK_PLAN: ReplacePlan = {
  preview_id: 'rpl_1', old: 'e1', target: 'e1', backup_at: '2026-12-21T04:00:00+00:00', old_model: 'Linksys E8450',
  new_model: 'GL.iNet GL-MT6000', address: '192.0.2.1', gateway: true, ports_matter: false,
  items: [
    { code: 'package', state: 'missing', names: ['wireguard-tools', 'ddns-scripts'] },
    { code: 'access', state: 'missing', names: [] },
    { code: 'fewer_sockets', state: 'changed', names: [] },
    { code: 'name', state: 'taken', names: ['router-flur'] },
    { code: 'networks', state: 'taken', names: ['lan', 'wan', 'gast'] },
    { code: 'address', state: 'taken', names: ['192.0.2.1'] },
    { code: 'wifi', state: 'taken', names: ['Familie', 'Gäste'] },
    { code: 'fixed_addresses', state: 'taken', names: ['drucker', 'fernseher'] },
    { code: 'dhcp', state: 'taken', names: [] },
    { code: 'firewall', state: 'taken', names: [] },
    { code: 'port_forwards', state: 'taken', names: ['Webseite'] },
  ],
  ports: [{ old: 'lan1', new: 'lan1', job: 'lan' }, { old: 'lan2', new: 'lan2', job: 'lan' }, { old: 'wan', new: 'eth1', job: 'wan' }],
  new_ports: ['lan1', 'lan2', 'lan3', 'eth1'],
};

export const mockRun = (more: Partial<ReplaceRun> = {}): ReplaceRun => ({
  old: 'e1', target: 'e1', old_title: 'Router Flur', target_title: 'Router Flur', model: 'GL.iNet GL-MT6000', started_at: 0, finished_at: null,
  state: 'running', phase: 'checking', reason: null, warnings: [], wifi: 0, wifi_expected: 4, can_undo: false, extra_entry: false, ...more,
});

const ORDER: ReplacePhase[] = ['checking', 'preparing', 'restarting', 'verifying', 'saving'];

/** Plays a replacement in steps of ``pace`` ms. */
export function createMockReplaceApi(scenario = 'default', pace = 1500, isAdmin = true): ReplaceApi {
  const state: ReplaceState = structuredClone(MOCK_REPLACE);
  state.released = scenario !== 'locked';
  if (scenario === 'none') state.routers.forEach(r => { r.backup = 'none'; });
  const answer = async () => structuredClone(state);
  let plan = MOCK_PLAN;
  const refuse = (code: string) => { throw new TopologyFetchError('HTTP 409', 409, code); };

  const play = () => {
    const run = state.run!;
    if (run.phase === 'going_back') { run.state = 'reverted'; return; }
    if (run.phase === 'verifying' && scenario === 'fail') Object.assign(run, { phase: 'going_back', reason: 'no_web' });
    else if (run.phase === 'restarting' && scenario === 'unclear') { Object.assign(run, { state: 'unclear', reason: 'not_back' }); return; }
    else if (run.phase === 'saving') { Object.assign(run, { state: 'done', can_undo: true, warnings: scenario === 'ap' ? ['wifi_silent', 'ssh_key'] : [] }); return; }
    else run.phase = ORDER[ORDER.indexOf(run.phase) + 1];
    if (run.phase === 'saving') run.wifi = scenario === 'ap' ? 3 : 4;
    setTimeout(play, pace);
  };

  return {
    isAdmin: () => isAdmin,
    load: answer,
    preview: async (old, target, ports = {}) => {
      if (target === 'e2') refuse('login_refused');
      plan = { ...MOCK_PLAN, old, target };
      if (scenario === 'ap') {
        const jobs = { lan1: 'lan', lan2: 'vlan', lan3: 'vlan', wan: 'vlan' } as const;
        const found: Record<string, string | null> = { lan1: 'lan1', lan2: 'lan2', lan3: null, wan: 'eth1', ...ports };
        plan = {
          ...plan, gateway: false, ports_matter: true,
          items: [
            { code: 'socket_missing', state: 'missing', names: Object.keys(found).filter(k => found[k] === null) },
            { code: 'band_missing', state: 'missing', names: ['6g'] }, { code: 'address_by_dhcp', state: 'changed', names: [] },
            { code: 'networks', state: 'taken', names: ['lan', 'iot', 'gast'] }, { code: 'wifi', state: 'taken', names: ['Familie', 'Gäste'] },
          ].filter(i => i.code !== 'socket_missing' || i.names.length > 0) as ReplacePlan['items'],
          ports: Object.entries(jobs).map(([port, job]) => ({ old: port, new: found[port], job })),
          new_ports: ['lan1', 'lan2', 'eth1'],
        };
      }
      return structuredClone(plan);
    },
    startFile: async () => {
      if (!state.released) refuse('not_released');
      return { name: 'openwrt-startdatei.tar.gz', content: btoa('mock') };
    },
    start: async () => {
      if (!state.released) refuse('not_released');
      const target = state.routers.find(r => r.entry_id === plan.target)!;
      state.run = mockRun({ target: plan.target, target_title: target.title, extra_entry: plan.target !== plan.old });
      setTimeout(play, pace);
      return answer();
    },
    undo: async () => {
      Object.assign(state.run!, { state: 'running', phase: 'going_back', can_undo: false, warnings: [] });
      setTimeout(play, pace);
      return answer();
    },
    close: async () => {
      state.run = null;
      return answer();
    },
  };
}
