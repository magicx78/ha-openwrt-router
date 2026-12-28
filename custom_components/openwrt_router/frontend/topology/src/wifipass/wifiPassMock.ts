/** wifiPassMock.ts — invented routers for the dev page (?wifipassmock[=locked|silent|fail|mixed|differ]) and the tests. */

import { TopologyFetchError } from '../api';
import type { PasswordRun, PasswordState, RunPhase, WifiPassApi } from './wifiPassApi';

export const MOCK_WIFIPASS: PasswordState = {
  released: true,
  routers: 4,
  networks: [
    { ssid: 'Familie', routers: 3, active: true, devices: 4 },
    { ssid: 'Gäste', routers: 2, active: false, devices: 0 },
  ],
  run: null,
};

export const mockRun = (more: Partial<PasswordRun> = {}): PasswordRun => ({
  ssid: 'Familie', started_at: 0, finished_at: null, state: 'running', phase: 'checking', reason: null, same_elsewhere: [],
  routers: ['Router Flur', 'Router Dachboden', 'Router Keller', 'Router Labor'].map((title, i) => ({ entry_id: `e${i + 1}`, title, state: 'waiting', reason: null })),
  devices: [], ...more,
});

/** The invented present passwords. */
export const MOCK_CURRENT: Record<string, string> = { Familie: 'altes-passwort', 'Gäste': 'willkommen-2020' };

const DEVICES = ['Annas Handy', 'Drucker', 'Fernseher Wohnzimmer', null].map((name, i) => ({ mac: `02:00:00:00:00:0${i + 1}`, name, back: false }));
const ORDER: RunPhase[] = ['checking', 'preparing', 'applying', 'verifying', 'saving'];

/** Plays a change in steps of ``pace`` ms. */
export function createMockWifiPassApi(scenario = 'default', pace = 1500, isAdmin = true): WifiPassApi {
  const state: PasswordState = structuredClone(MOCK_WIFIPASS);
  state.released = scenario !== 'locked';
  const answer = async () => structuredClone(state);

  const play = (skip: string[]) => {
    const run = state.run!;
    const having = run.routers.filter(r => r.entry_id !== 'e4');
    const next = ORDER[ORDER.indexOf(run.phase) + 1];
    if (run.phase === 'checking' && scenario === 'silent' && !skip.includes('e3')) {
      run.routers.forEach(r => { r.state = 'ready'; });
      Object.assign(run.routers[2], { state: 'error', reason: 'no_answer' });
      Object.assign(run, { state: 'failed', reason: 'router_check' });
      return;
    }
    if (run.phase === 'going_back') {
      having.forEach(r => { Object.assign(r, { state: 'old', reason: null }); });
      run.state = 'reverted';
      return;
    }
    if (run.phase === 'verifying' && scenario === 'fail') {
      Object.assign(run, { phase: 'going_back', reason: 'not_confirmed' });
      run.routers[1].reason = 'not_confirmed';
    } else if (next) {
      run.phase = next;
      if (next === 'preparing') run.routers.forEach(r => { r.state = skip.includes(r.entry_id) ? 'skipped' : r.entry_id === 'e4' ? 'without' : 'ready'; });
      if (next === 'applying') run.devices = structuredClone(DEVICES);
      if (next === 'verifying') having.filter(r => r.state === 'ready').forEach(r => { r.state = 'changed'; });
    } else {
      having.filter(r => r.state === 'changed').forEach(r => { r.state = 'saved'; });
      run.state = 'done';
      run.same_elsewhere = ['Garten'];
      if (scenario === 'mixed') { run.state = 'mixed'; run.reason = 'not_saved'; Object.assign(run.routers[1], { state: 'old' }); }
      const back = () => {
        const device = run.devices.slice(0, 3).find(d => !d.back);
        if (device) { device.back = true; setTimeout(back, pace * 3); }
      };
      setTimeout(back, pace * 2);
      return;
    }
    setTimeout(() => play(skip), pace);
  };

  return {
    isAdmin: () => isAdmin,
    load: answer,
    change: async (ssid, _password, skip = []) => {
      if (!state.released) throw new TopologyFetchError('HTTP 409', 409, 'not_released');
      state.run = mockRun({ ssid });
      setTimeout(() => play(skip), pace);
      return answer();
    },
    current: async ssid => (scenario === 'differ'
      ? { passwords: [{ password: MOCK_CURRENT[ssid], routers: ['Router Dachboden', 'Router Flur'] }, { password: 'noch-ein-altes', routers: ['Router Keller'] }], silent: ['Router Labor'] }
      : { passwords: [{ password: MOCK_CURRENT[ssid], routers: ['Router Dachboden', 'Router Flur', 'Router Keller'] }], silent: [] }),
    compare: async (ssid, password) => ({ same: password !== MOCK_CURRENT[ssid] ? 'none' : scenario === 'differ' ? 'some' : 'all' }),
    dismiss: async () => {
      state.run = null;
      return answer();
    },
  };
}
