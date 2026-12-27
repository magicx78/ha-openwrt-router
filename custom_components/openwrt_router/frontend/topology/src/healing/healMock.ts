/** DEV/TEST ONLY — invented answers (?healmock=…); dropped from the production build. */

import type { Detail } from '../enterprise/selfhealing/shTypes';
import type { Automation, Choice, HealApi } from './healApi';

const NOW = 1_797_000_000;
const R1 = `rtr_${'1'.repeat(32)}`;
const R2 = `rtr_${'2'.repeat(32)}`;
const id = (n: number) => `rem_${String(n).padStart(32, '0')}`;

/** locked (as delivered), ask (first latch open), open (both), auto (switched on), trial (one router released), manual (a repair without proof), off. */
export function mockAutomation(scenario: string, admin = true): Automation {
  const choice: Choice = scenario === 'auto' ? 'auto' : scenario === 'locked' || scenario === 'off' || scenario === 'open' || scenario === 'trial' ? 'watch' : 'ask';
  const fault = scenario === 'locked' || scenario === 'ask';
  const base: Automation = {
    status: scenario === 'off' ? 'module_disabled' : 'on',
    generated_at: NOW,
    write_path_released: scenario !== 'locked' && scenario !== 'off',
    trial: scenario === 'trial',
    auto_released: ['open', 'trial', 'auto', 'manual'].includes(scenario),
    choice,
    counts: { routers: 2, watch: 0, ask: 0, auto: 0, [choice]: 2, faults: fault ? 1 : 0, waiting_approval: 0 },
    viewer: { admin, session: true },
  };
  if (!admin) return base;
  return {
    ...base,
    limits: { min_fault_age_s: 600, per_router_24h: 1, fleet_24h: 2 },
    routers: [
      { router_id: R1, name: 'AP Test 1', choice, effective: scenario === 'manual' ? 'watch' : choice, held: scenario === 'manual', released: scenario !== 'locked' },
      { router_id: R2, name: 'Router Test', choice, effective: choice, held: false, released: scenario !== 'locked' && scenario !== 'trial' },
    ],
    faults: fault ? [{ action_id: id(1), router_id: R1, name: 'AP Test 1', since: NOW - 900, outcome: 'would_repair', reasons: [] }] : [],
    repairs: scenario === 'auto' || scenario === 'manual'
      ? [{ action_id: id(2), router_id: R1, name: 'AP Test 1', state: scenario === 'manual' ? 'manual_recovery_required' : 'resolved', automatic: true, updated_at: NOW - 86_000 }] : [],
    dry_run: [
      { router_id: R1, name: 'AP Test 1', outcome: 'would_repair', reasons: [], checks: [], first_at: NOW - 900, last_at: NOW - 300 },
      { router_id: R2, name: 'Router Test', outcome: 'ask', reasons: ['auto_others_depend', 'auto_dhcp_server', 'auto_check_blocked'], checks: ['backup_present'], first_at: NOW - 90_000, last_at: NOW - 90_000 },
      { router_id: R1, name: 'AP Test 1', outcome: 'gone', reasons: ['auto_too_young'], checks: [], first_at: NOW - 200_000, last_at: NOW - 199_700 },
    ],
  };
}

export function createMockHealApi(scenario: string, admin = true): HealApi {
  let data = mockAutomation(scenario, admin);
  let polls = 0;
  const never = () => Promise.reject(new Error('mock: not used'));
  const detail = (state: string) => ({
    action: { actionId: id(3), routerId: R1, state, approvalBindingHash: 'a'.repeat(64), stateFingerprint: 'b'.repeat(64) },
    neighboursToConfirm: [{ token: 'c'.repeat(64), name: 'AP Test 2', reasons: ['dns'] }],
  }) as unknown as Detail;
  return {
    isAdmin: () => admin,
    load: () => Promise.resolve(data),
    choose: async (choice, _consent, routerId) => {
      await new Promise(r => setTimeout(r, 300));
      const routers = data.routers?.map(r => ((!routerId || r.router_id === routerId) && r.released !== false ? { ...r, choice, effective: choice } : r));
      const open = routers?.filter(r => r.released !== false) ?? [];
      const same = open.every(r => r.choice === open[0].choice);
      data = { ...data, routers, choice: same ? choice : 'mixed' };
    },
    read: { overview: never, actions: never, plan: never, settings: never, action: () => Promise.resolve(detail(++polls < 2 ? 'preflight' : 'waiting_approval')) },
    write: {
      preflight: () => { polls = 0; return Promise.resolve({ ok: true, code: 'preflight_started', actionId: id(3) }); },
      approve: () => {
        data = { ...data, counts: { ...data.counts, faults: 0 }, faults: [], repairs: [{ action_id: id(3), router_id: R1, name: 'AP Test 1', state: 'verifying', automatic: false, updated_at: NOW }] };
        return Promise.resolve({ ok: true, code: 'approved', actionId: id(3) });
      },
      setMode: never, reject: never, cancel: never, escalate: never, releaseStuck: never, releaseHold: never, acknowledgeBreaker: never,
    },
  };
}
