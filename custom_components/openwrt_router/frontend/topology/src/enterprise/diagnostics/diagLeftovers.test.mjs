// Details of a measurement point, the target and scope forms, "more than usual".
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  detailNote, evidenceView, linkText, parseDetail, sourceNote, unmeasuredTexts,
} from './diagDetail.ts';
import {
  DEFAULT_HTTP_PATH, EMPTY_TARGET, buildScopeUpdate, buildTarget, scopeDraft, splitList, withKind,
} from './diagTargets.ts';
import { DiagApiError, errorInfo, parseHistory, parseSettingsView, unusualTexts } from './diagnosticsLogic.ts';

const fact = (name, ok, stage = 'wan', family = 'ipv4') =>
  ({ stage, family, kind: 'fact', outcome: ok ? 'ok' : 'failed', ok, target_id: null, fact: name });
const RAW = {
  state: 'ready', detail: 'full', down_interfaces: [{ name: 'gast', vlan: true }],
  finding: {
    classification: 'wan_problem', change: null, evidence: [fact('wan_up', false)],
    also: [{ classification: 'dns_problem', stage: 'dns', family: 'ipv4' }],
    contradictions: [{ family: 'ipv4', upstream: 'wan', downstream: 'internet', reason: 'x' }],
    unmeasured: ['ipv4:gateway', 'ipv4:dns', 'ipv6:wan', 'kaputt'],
    chain: { stages: [
      { stage: 'wan', evidence: [fact('wan_up', false), fact('default_route', true)] },
      { stage: 'router', evidence: [fact('management_reachable', true, 'router', null)] },
      { stage: 'router', evidence: [fact('management_reachable', true, 'router', null)] },
    ] },
  },
  context: {
    configuration: { state: 'available', reason: null, changes: [{ cause_class: 'probable', hypothesis: 'config_change_interface', minutes_before: 4 }] },
    security: { state: 'context_unavailable', reason: 'security_center_off', incidents: null },
  },
};

test('details: every measured fact once, from the inside out', () => {
  const v = parseDetail(RAW);
  assert.deepEqual(v.evidence.map(e => e.fact), ['management_reachable', 'wan_up', 'default_route']);
  assert.deepEqual(evidenceView(v.evidence[1]), { place: 'WAN (IPv4)', text: 'WAN verbunden', result: 'nein', tone: 'critical' });
  assert.deepEqual(v.downInterfaces, [{ name: 'gast', vlan: true }]);
  assert.deepEqual(unmeasuredTexts(v.unmeasured), ['IPv4: Gateway, DNS', 'IPv6: WAN']);
  assert.equal(linkText(v.config.links[0]), 'Schnittstelle geändert, 4 Min. davor (als Ursache wahrscheinlich)');
});

test('details: "no" is neutral where the stage does not apply', () => {
  const v = parseDetail({ finding: { evidence: [], chain: { stages: [
    { stage: 'wan', family: 'ipv4', state: 'failed', evidence: [fact('default_route', false)] },
    { stage: 'wan', family: 'ipv6', state: 'not_applicable', evidence: [fact('default_route', false, 'wan', 'ipv6')] },
  ] } } });
  assert.deepEqual(v.evidence.map(e => [e.family, evidenceView(e).result, evidenceView(e).tone]), [['ipv4', 'nein', 'critical'], ['ipv6', 'nein', 'muted']]);
});

test('details: a source that cannot know never reads as "nothing happened"', () => {
  const v = parseDetail(RAW);
  assert.equal(v.security.links, null);
  assert.match(sourceNote(v.security, 'Kein Vorfall bekannt.'), /ist aus/);
  assert.equal(sourceNote({ state: 'available', reason: null, links: [] }, 'nichts'), 'nichts');
  assert.match(sourceNote({ state: 'partial', reason: 'neuer_code', links: [] }, 'nichts'), /unvollständig/);
});

test('details: brief, denied and broken answers', () => {
  assert.equal(detailNote('full'), null);
  assert.match(detailNote('brief'), /Administratoren/);
  for (const raw of [null, [], 'x', { finding: 7, context: [] }]) {
    const v = parseDetail(raw);
    assert.equal(v.hasFinding, false);
    assert.deepEqual(v.evidence, []);
  }
  assert.doesNotMatch(JSON.stringify(evidenceView({ stage: 'neu', family: null, kind: 'fact', outcome: null, ok: null, targetId: null, fact: 'neu_code' })), /neu/);
});

test('a target is checked for the obvious and carries its kind, port and place', () => {
  const d = { ...EMPTY_TARGET, id: 'internet-1', host: ' example.org ', confirmed: true };
  assert.deepEqual(buildTarget(d, []).target, { id: 'internet-1', kind: 'tcp', scope: 'external', host: 'example.org', port: 443, confirmed: true });
  assert.equal(buildTarget({ ...d, gateway: true }, []).target.stage, 'gateway');
  for (const bad of [{ id: 'Mit Leer' }, { id: '' }, { host: '  ' }, { port: '0' }, { port: '70000' }, { port: 'x' }]) {
    const r = buildTarget({ ...d, ...bad }, []);
    assert.equal(r.target, null);
    assert.ok(r.error);
  }
  assert.match(buildTarget(d, ['internet-1']).error, /schon/);
  assert.match(buildTarget(d, Array.from({ length: 16 }, (_, i) => `t${i}`)).error, /16/);
  assert.equal(withKind(d, 'dns').port, '53');
  assert.equal(withKind({ ...d, port: '8443' }, 'http').port, '8443');
});

test('scope lists: only what changed, a cleared name is null', () => {
  const s = parseSettingsView({ settings: { internal_networks: ['10.0.0.0/24'], local_domains: [], dns_query_name: 'example.org', http_path: '/x' } }).settings;
  const d = scopeDraft(s);
  assert.deepEqual(buildScopeUpdate(s, d), { update: {}, error: null });
  assert.deepEqual(splitList('a, b\n\nb c'), ['a', 'b', 'c']);
  assert.deepEqual(
    buildScopeUpdate(s, { networks: '', domains: 'lan', dnsName: ' ', httpPath: '' }).update,
    { internal_networks: [], local_domains: ['lan'], dns_query_name: null, http_path: DEFAULT_HTTP_PATH },
  );
  assert.ok(buildScopeUpdate(s, { ...d, networks: Array.from({ length: 33 }, (_, i) => `n${i}`).join('\n') }).error);
});

test('a refused settings change says why, an unknown reason is not echoed', () => {
  const text = reason => errorInfo(new DiagApiError(400, 'invalid_request', { reason })).message;
  assert.match(text('target.not_internal_network'), /internen Netz/);
  assert.match(text('scope_policy.invalid'), /192\.168\.1\.0\/24/);
  assert.doesNotMatch(text('target.neu'), /neu/);
});

test('only a series that is worse than usual says so', () => {
  const series = baselines => parseHistory({ series: [{ point: 'ha', target_id: 't', windows: {}, baselines }] }).series[0];
  assert.deepEqual(unusualTexts(series({ jitter_ms: 'degraded', latency_ms: 'normal', loss_pct: 'learning' })), ['Jitter höher als üblich']);
  assert.deepEqual(unusualTexts(series(undefined)), []);
});
