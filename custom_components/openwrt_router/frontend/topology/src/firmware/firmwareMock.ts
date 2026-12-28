/** firmwareMock.ts — invented routers for the dev page (?firmwaremock[=locked|trial|owut|fail]) and the tests. */

import { TopologyFetchError } from '../api';
import type { FirmwareApi, FirmwareRouter, FirmwareRunItem, FirmwareState, FirmwareStep } from './firmwareApi';

const router = (n: number, title: string, more: Partial<FirmwareRouter> = {}): FirmwareRouter => ({
  entry_id: `e${n}`, title, installed: '25.12.1', target: '25.12.7', blocked: null, gateway: false, hops: 1, ...more,
});

export const MOCK_FIRMWARE: FirmwareState = {
  released: true,
  routers: [
    router(5, 'Router Labor', { installed: 'SNAPSHOT', target: null, blocked: 'snapshot', hops: null }),
    router(4, 'Repeater Garten', { hops: 2, installed: '25.12.2' }),
    router(2, 'Router Dachboden'),
    router(3, 'Router Keller', { installed: '25.12.7', blocked: 'current' }),
    router(1, 'Router Flur', { gateway: true, hops: 0 }),
  ],
  check: null,
  run: null,
};

const STEPS: FirmwareStep[] = ['checking', 'backup', 'building', 'installing', 'restarting', 'verifying', 'done'];

/** Plays a check and a run in steps of ``pace`` ms. "fail": the second router does not come back. */
export function createMockFirmwareApi(scenario = 'default', pace = 1500, isAdmin = true): FirmwareApi {
  const state: FirmwareState = structuredClone(MOCK_FIRMWARE);
  state.released = scenario !== 'locked';
  if (scenario === 'trial') {
    state.trial = true;
    state.routers.filter(r => r.blocked === null && r.entry_id !== 'e2').forEach(r => { r.blocked = r.entry_id === 'e4' ? 'no_memory' : 'not_released'; });
  }
  const answer = async () => structuredClone(state);
  const refuse = (code: string) => new TopologyFetchError('HTTP 409', 409, code);

  const play = () => {
    const run = state.run!;
    const item = run.items.find(i => !['done', 'failed', 'skipped'].includes(i.step));
    if (item && (item.step === 'waiting' || item.step === 'building') && run.stopping) {
      run.items.filter(i => i.step === 'waiting' || i === item).forEach(i => Object.assign(i, { step: 'skipped', reason: 'stopped' }));
      Object.assign(run, { state: 'stopped', stopping: false });
      return;
    }
    if (!item) {
      run.state = 'done';
      return;
    }
    const steps = STEPS.filter(s => run.backup || s !== 'backup');
    if (scenario === 'fail' && run.items.indexOf(item) === 1 && item.step === 'restarting') {
      Object.assign(item, { step: 'failed', failed_at: 'restarting', reason: 'not_back' });
      run.items.filter(i => i.step === 'waiting').forEach(i => Object.assign(i, { step: 'skipped', reason: 'failed' }));
      run.state = 'failed';
      return;
    }
    item.step = steps[steps.indexOf(item.step) + 1];
    if (item.step === 'done') {
      const done = state.routers.find(r => r.entry_id === item.entry_id)!;
      Object.assign(done, { installed: item.target, blocked: 'current' });
    }
    setTimeout(play, pace);
  };

  return {
    isAdmin: () => isAdmin,
    load: answer,
    check: async (ids, backup, prepare = false) => {
      if (!state.released) throw refuse('not_released');
      const chosen = state.routers.filter(r => ids.includes(r.entry_id));
      const check = {
        backup, prepare, state: 'running' as const, reason: null, approval_id: null,
        items: chosen.map(r => ({
          entry_id: r.entry_id, title: r.title, installed: r.installed!, target: r.target!, error: null, detail: '',
          lost: r.gateway ? ['/usr/bin/eigenes-skript', '/root/notizen.txt'] : [],
        })),
      };
      state.check = check;
      setTimeout(() => {
        if (state.check !== check) return;
        const missing = scenario === 'owut' && !prepare;
        if (missing) check.items.forEach(i => Object.assign(i, { error: 'no_owut' }));
        Object.assign(check, { state: 'ready', approval_id: missing ? null : 'apr_mock' });
      }, pace);
      return answer();
    },
    start: async () => {
      if (!state.check) throw refuse('no_check');
      const items = state.check.items.map((i): FirmwareRunItem => ({
        entry_id: i.entry_id, title: i.title, installed: i.installed, target: i.target,
        step: 'waiting', since: null, failed_at: null, reason: null, detail: '',
      }));
      state.run = { backup: state.check.backup, started_at: 0, finished_at: null, items, state: 'running', stopping: false };
      state.check = null;
      setTimeout(play, pace);
      return answer();
    },
    stop: async () => {
      if (state.run?.state === 'running') state.run.stopping = true;
      else state.check = null;
      return answer();
    },
    dismiss: async () => {
      if (state.run?.state !== 'running') state.run = null;
      return answer();
    },
  };
}
