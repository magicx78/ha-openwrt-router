/** helpMock.ts — DEV ONLY: invented answers (dropped from the build). */

import type { HelpApi, HelpResult, HelpStep } from './helpModel';

const at = (minutesAgo: number): number => Math.floor(Date.now() / 1000) - minutesAgo * 60;

const steps = (changes: Partial<Record<string, Partial<HelpStep>>> = {}): HelpStep[] => [
  { id: 'device', state: 'ok', place: 'wifi', router: 'Flur', weak: false, paused: false, online: true },
  { id: 'wifi', state: 'ok' },
  { id: 'router', state: 'ok', down: [], total: 3 },
  { id: 'internet', state: 'ok', value: 'ok' },
].map(s => ({ ...s, ...changes[s.id] }));

export function mockHelp(scenario: string): HelpResult {
  const make = (cause: string, names: string[], changes = {}, outage: HelpResult['outage'] = null): HelpResult =>
    ({ cause, names, steps: steps(changes), outage });
  const gone = { state: 'bad', online: false };
  switch (scenario) {
    case 'provider': return make('provider', [], { internet: { state: 'bad', value: 'provider' } }, { start: at(12), end: null, ongoing: true });
    case 'main_down': return make('main_down', ['Hauptrouter'], {
      device: gone, router: { state: 'bad', down: ['Hauptrouter'] }, internet: { state: 'unknown', value: 'hidden' },
    });
    case 'router_down': return make('router_down', ['Werkstatt'], { router: { state: 'warn', down: ['Werkstatt'] } });
    case 'weak': return make('weak', ['Flur'], { device: { state: 'warn', weak: true } });
    case 'device': return make('device', [], { device: gone });
    default: return make('ok', [], {}, { start: at(50), end: at(43), ongoing: false });
  }
}

export function createMockHelpApi(scenario: string): HelpApi {
  const wait = <T,>(value: T): Promise<T> => new Promise(done => setTimeout(() => done(value), 700));
  return {
    deviceOnline: () => wait(scenario !== 'device' && scenario !== 'main_down' && scenario !== 'offline'),
    check: () => (scenario === 'offline' ? Promise.reject(new Error('mock')) : wait(mockHelp(scenario))),
  };
}
