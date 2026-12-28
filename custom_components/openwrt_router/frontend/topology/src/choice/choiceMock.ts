/** choiceMock.ts — DEV ONLY: invented devices (dropped from the build). */

import type { ChoiceApi, ChoiceData, ChoiceDevice } from './choiceModel';

const device = (over: Partial<ChoiceDevice>): ChoiceDevice => ({
  name: 'Tablet', id: '00:01', kind: 'better', router: 'Hauptrouter', band: '5g', signal_dbm: -78,
  better_router: 'Flur', better_dbm: -58, compared: true, sign_ins_24h: 2, routers: ['Hauptrouter', 'Flur'],
  cause: 'no_steering', cause_router: 'Flur', ...over,
});
const none = { better_router: null, better_dbm: null };

export function mockChoice(scenario: string): ChoiceData {
  const devices = scenario === 'hints' ? [
    device({}),
    device({ ...none, name: 'Handy', id: '00:02', kind: 'restless', router: 'Büro', signal_dbm: -75, sign_ins_24h: 35, routers: ['Büro', 'Flur'], cause: 'two_radios', cause_router: 'Büro' }),
    device({ ...none, name: null, id: '00:03', kind: 'weak', router: 'Flur', band: '2.4g', signal_dbm: -83, compared: false, routers: ['Flur'], cause: 'position', cause_router: null }),
  ] : [];
  return {
    state: scenario as ChoiceData['state'], routers: scenario === 'single' ? 1 : 4, total: scenario === 'unknown' ? 0 : 24, compared: scenario === 'unknown' ? 0 : 9,
    counts: { better: scenario === 'hints' ? 1 : 0, restless: scenario === 'hints' ? 1 : 0, weak: scenario === 'hints' ? 1 : 0 },
    devices, gaps: { no_steering: scenario === 'hints' ? ['Flur'] : [], two_radios: scenario === 'hints' ? ['Büro'] : [], steering_nowhere: false },
  };
}

export const createMockChoiceApi = (scenario: string): ChoiceApi => ({ load: () => Promise.resolve(mockChoice(scenario)) });
