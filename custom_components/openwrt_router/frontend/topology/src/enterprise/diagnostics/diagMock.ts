/**
 * diagMock.ts — DEV ONLY (?diagmock): the Network Diagnostics tab with invented
 * data in memory. Dropped from the production build.
 */

import { parseDetail } from './diagDetail.ts';
import { DiagApiError, parseHistory, parseOverview, parseRunResult, parseSettingsView } from './diagnosticsLogic.ts';
import type { DiagApi, NewTarget } from './diagnosticsTypes';

const AP = `rtr_${'a'.repeat(32)}`;
const GW = `rtr_${'b'.repeat(32)}`;
const now = () => Date.now() / 1000;
const stage = (name: string, state: string, family = 'ipv4') => ({ stage: name, family, state, basis: 'direct' });
const fact = (name: string, ok: boolean, at: string, family: string | null = 'ipv4') =>
  ({ stage: at, family, kind: 'fact', outcome: ok ? 'ok' : 'failed', ok, target_id: null, fact: name });
const summary = (mean: number, jitter: number) =>
  ({ answered: 90, lost: 1, gaps: 0, expected: 96, coverage: 0.95, mean_ms: mean, jitter_ms: jitter, loss_pct: 1.1 });

export function createMockDiagApi(admin: boolean): DiagApi {
  let settings: Record<string, unknown> = {
    enabled: true, periodic: true, interval_s: 300, ha_resolver_internal: false, auto_checks: true, router_tests: true, router_test_interval_s: 900,
    internal_networks: ['10.20.0.0/24'], local_domains: ['lan'], dns_query_name: null, http_path: '/generate_204',
    targets: [
      { id: 'internet-1', kind: 'tcp', scope: 'external', port: 443, confirmed: true },
      { id: 'namensserver', kind: 'dns', scope: 'internal', port: 53, confirmed: false },
    ],
  };
  type Stored = { id: string; confirmed: boolean };
  const view = () => parseSettingsView({
    state: 'ready', reasons: [], settings,
    targets: (settings.targets as Stored[]).map(t => ({ ...t, usable: t.confirmed, reason: t.confirmed ? 'ok' : 'target.not_confirmed' })),
    load: { ha: { rounds_per_day: 288, packets_per_day: 2592, run_limit: { max_runs: 3, window_s: 600 } }, router: { rounds_per_day: 96, packets_per_day: 576 } },
  });
  const wanDown = { classification: 'wan_problem', severity: 'critical', cause_class: 'confirmed', cause_stage: 'wan', stage: 'wan', family: 'ipv4', summary: 'wan_problem', recommendation: 'check_wan_connection_and_provider', unmeasured_count: 2 };
  return {
    overview: async () => parseOverview({
      state: 'ready', reasons: [], enabled: true, last_run: { ts: now() - 120, probes: 1 },
      fleet: { score: 71, score_coverage: 0.7, low_confidence: false, routers: 2, routers_scored: 2, routers_unknown: 0, ha_state: 'partial', findings_active: 1, ha_latency_ms: 18.2, ha_loss_pct: 1.1, dns_ms: null },
      ha: { state: 'partial', reason: 'partially_measured', finding: { classification: 'partially_measured', severity: 'info', summary: 'partially_measured', unmeasured_count: 9 }, chain: [stage('internet', 'healthy'), stage('dns', 'unknown')], hint: 'auto_off' },
      routers: {
        [GW]: { state: 'problem', reason: 'wan_problem', finding: wanDown, chain: [stage('router', 'healthy'), stage('gateway', 'healthy'), stage('wan', 'failed'), stage('internet', 'unknown'), stage('dns', 'unknown')], score: { score: 60, coverage: 0.7, low_confidence: false }, down_interfaces: 1 },
        [AP]: { state: 'partial', reason: 'partially_measured', finding: { classification: 'partially_measured', severity: 'info', summary: 'partially_measured', unmeasured_count: 2 }, chain: [stage('router', 'healthy'), stage('gateway', 'healthy'), stage('wan', 'not_applicable')], hint: 'tests_off', score: { score: 88, coverage: 0.8, low_confidence: false } },
      },
    }),
    history: async () => parseHistory({
      state: 'ready', reasons: [], windows: ['1h', '24h', '7d', '30d'], gaps: 1,
      series: [
        { point: 'ha', target_id: 'internet-1', kind: 'tcp', family: 'ipv4', windows: { '1h': summary(18, 9), '24h': summary(17, 2) }, baselines: { latency_ms: 'normal', loss_pct: 'normal', jitter_ms: 'degraded' } },
        { point: AP, target_id: 'next_hop', kind: 'icmp', family: 'ipv4', windows: { '24h': summary(3, 1) }, baselines: { latency_ms: 'learning' } },
      ],
    }),
    details: async id => parseDetail(id === GW ? {
      detail: admin ? 'full' : 'brief',
      finding: admin ? {
        ...wanDown, unmeasured: ['ipv4:internet', 'ipv4:dns'],
        also: [{ classification: 'routing_problem', stage: 'wan', family: 'ipv4' }], contradictions: [],
        chain: { stages: [{ evidence: [fact('management_reachable', true, 'router', null), fact('interface_up', false, 'router', null)] }, { evidence: [fact('wan_up', false, 'wan'), fact('default_route', false, 'wan')] },
          { stage: 'wan', family: 'ipv6', state: 'not_applicable', evidence: [{ ...fact('default_route', false, 'wan'), family: 'ipv6' }] },
          { evidence: [{ stage: 'gateway', family: 'ipv4', kind: 'icmp', outcome: 'ok', ok: true, target_id: 'next_hop', fact: null }] }] },
      } : wanDown,
      down_interfaces: admin ? [{ name: 'gast', vlan: true }] : undefined,
      context: {
        configuration: { state: 'available', reason: null, changes: [{ cause_class: 'probable', hypothesis: 'config_change_interface', minutes_before: 4 }] },
        security: { state: 'context_unavailable', reason: 'security_center_off', incidents: null },
      },
    } : { detail: admin ? 'full' : 'brief', finding: { unmeasured: ['ipv4:dns'] }, context: null, probes: id === null && admin ? [{ target_id: 'internet-1', kind: 'tcp', outcome: 'ok', rtt_ms: 18.2, ts: now() - 120 }] : [] }),
    settings: async () => view(),
    updateSettings: async update => {
      const { add_targets: add = [], confirm_targets: confirm = [], remove_targets: remove = [], ...rest } = update;
      if (add.some((t: NewTarget) => t.host.startsWith('127.'))) throw new DiagApiError(400, 'invalid_request', { reason: 'target.loopback' });
      const targets = (settings.targets as Stored[])
        .map(t => (confirm.includes(t.id) ? { ...t, confirmed: true } : t))
        .filter(t => !remove.includes(t.id));
      settings = { ...settings, ...rest, targets: [...targets, ...add] };
      return view();
    },
    run: async ids => parseRunResult({ status: 'success', probes: ids.length, refused: [], results: ids.map(id => ({ target_id: id, kind: 'tcp', family: 'ipv4', outcome: 'ok', rtt_ms: 18 })), finding: null }),
  };
}
