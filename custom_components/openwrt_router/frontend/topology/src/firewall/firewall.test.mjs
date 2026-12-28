// Firewall: wording, one answer for all routers, the form and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/firewall-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './firewallModel';",
        "export * from './firewallMock';",
        "export { createFirewallApi } from './firewallApi';",
        "export { TopologyFetchError } from '../api';",
        "export { FirewallCard } from './FirewallCard';",
        "export { FirewallView } from './FirewallView';",
        "export { installFirewall } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const render = (View, initial, admin = true) =>
  renderToStaticMarkup(React.createElement(View, { api: M.createMockFirewallApi('open', admin), initial }));
const mock = scenario => M.createMockFirewallApi(scenario, true, 0);
const row = (data, src, dest) => M.fleetNetworks(data).find(n => n.zone === src).rows.find(r => r.dest === dest);

test('the headline follows the worst finding and admits gaps', async () => {
  assert.equal(M.firewallHead(M.mockFirewall('open')).tone, 'bad');
  assert.equal(M.firewallHead(M.mockFirewall('safe')).tone, 'ok');
  const one = M.mockFirewall('safe');
  one.routers[1].state = 'unreachable';
  assert.equal(M.firewallHead(one).tone, 'unknown');
  one.routers.forEach(r => { r.state = 'unreachable'; });
  assert.match(M.firewallHead(one).title, /nicht lesen/);
  assert.equal(M.firewallHead({ ...one, routers: [] }).tone, 'unknown');
  const none = M.mockFirewall('safe');
  none.routers.forEach(r => Object.assign(r, { state: 'none', networks: [], access: [], findings: [] }));
  assert.equal(M.firewallHead(none).tone, 'unknown');
  // a hint alone asks for nothing
  const hint = M.mockFirewall('open');
  hint.routers[0].findings = hint.routers[0].findings.filter(f => f.level === 'hint');
  assert.equal(M.firewallHead(hint).tone, 'ok');
});

test('one row speaks for every router that uses both networks', () => {
  const data = M.mockFirewall('open');
  assert.equal(row(data, 'guest', 'lan').allowed, true);
  // the access points know the guest network only by name: only the gateway decides
  assert.deepEqual(row(data, 'guest', 'lan').routers.map(r => r.id), ['gw']);
  assert.equal(row(data, 'lan', 'router').routers.length, 3);
  data.routers[1].access.find(a => a.src === 'lan' && a.dest === 'router').allowed = false;
  assert.equal(row(data, 'lan', 'router').allowed, null);
});

test('exceptions are shown in words, switched-off ones too, everyday ones not', () => {
  const data = M.mockFirewall('open');
  assert.deepEqual(row(data, 'iot', 'lan').exceptions.map(e => e.rule.name), ['Drucker für das Smart Home']);
  assert.deepEqual(row(data, 'iot', 'wan').exceptions.map(e => e.rule.enabled), [false]);
  assert.deepEqual(row(data, 'iot', 'router').exceptions, []);
  assert.equal(row(data, 'iot', 'router').basics, true);
  const rule = row(data, 'iot', 'lan').exceptions[0].rule;
  assert.equal(M.ruleDetail(rule, data.devices), 'nur zu Drucker · Port 631 · TCP');
  assert.equal(M.ruleDetail(rule, []), 'nur zu 192.0.2.20 · Port 631 · TCP');
  assert.equal(M.timeText({ weekdays: ['Mon', 'Sun'], start_time: '22:00:00', stop_time: null }), 'Mo, So, ab 22:00 Uhr');
});

test('names of networks and sentences', () => {
  const roles = M.rolesOf(M.mockFirewall('open').routers);
  assert.equal(M.changeText({ src: 'guest', dest: 'lan', allowed: false }, roles), 'Gäste dürfen nicht mehr ins Heimnetz.');
  assert.equal(M.changeText({ src: 'vpn', dest: 'router', allowed: true }, roles), 'Geräte im VPN dürfen an die Einstellungen des Routers.');
  assert.equal(M.networkName('lab', roles), 'Netz „lab“');
  // two networks with the same purpose are told apart
  assert.equal(M.networkName('guest', { ...roles, guest2: 'guest' }), 'Gäste „guest“');
  assert.equal(M.sourceText('guest', { ...roles, guest2: 'guest' }), 'Geräte im Netz „guest“');
  assert.equal(M.changeLines([{ src: 'guest', dest: 'lan', allowed: false }, { src: 'guest', dest: 'lan', allowed: false, router: 'x' }], roles).length, 1);
});

test('a change without a new way names what was asked', () => {
  assert.deepEqual(M.runLines({ changes: [], title: 'Regel „X“ anlegen', undo: false }, {}), ['Regel „X“ anlegen']);
  assert.deepEqual(M.runLines({ changes: [], title: 'Regel „X“ anlegen', undo: true }, {}), ['Zurückgenommen: Regel „X“ anlegen']);
  assert.deepEqual(M.runLines({ changes: [], title: '', undo: false }, {}), []);
});

test('the same finding on several routers is one entry', () => {
  const data = M.mockFirewall('open');
  data.routers[1].findings = [structuredClone(data.routers[0].findings[0])];
  const first = M.fleetFindings(data)[0];
  assert.deepEqual(first.routers.map(r => r.id), ['gw', 'ap1']);
});

test('every finding and every refusal of the backend has its own words', () => {
  const kinds = ['off', 'internet_to_router', 'internet_to_network', 'all_forwarded', 'router_admin', 'no_basics', 'into_home', 'upstream_open', 'role_unknown'];
  const titles = kinds.map(kind => M.findingText({ kind, ops: [], src: 'guest', dest: 'lan' }, { guest: 'guest', lan: 'home' }).title);
  assert.equal(new Set(titles).size, kinds.length);
  const codes = [
    'locks_out', 'opens_internet', 'belongs_to_ports', 'standard_rule', 'rule_decides', 'policy_decides', 'unknown_network', 'nothing_changes', 'config_changed',
    'changed_since', 'unsaved_changes', 'not_running', 'old_openwrt', 'bad_rules', 'login_refused', 'not_root', 'no_answer', 'busy', 'unreadable', 'bad_address',
    'bad_port', 'bad_mac', 'bad_time', 'bad_name', 'port_needs_protocol', 'revert_failed', 'not_editable',
  ];
  for (const code of codes) assert.notEqual(M.refusalText(code), M.refusalText('something'), code);
  for (const code of ['not_allowed', 'preview_expired', 'others_at_work', 'not_ready', 'no_undo', 'locks_out']) {
    assert.notEqual(M.errorText(new M.TopologyFetchError('x', 409, code)), M.errorText(new Error('x')), code);
  }
  assert.match(M.errorText(new M.TopologyFetchError('x', 403)), /Administratoren/);
});

test('the form: what it refuses and what it sends', () => {
  const draft = { ...M.emptyDraft('guest', 'lan'), name: ' Drucker ', ports: '631, 9100-9102', destIp: '192.0.2.20' };
  assert.equal(M.draftProblem(draft), null);
  const values = M.draftValues(draft);
  assert.equal(values.name, 'Drucker');
  assert.deepEqual(values.dest_port, ['631', '9100-9102']);
  assert.deepEqual(values.proto, ['tcp', 'udp']);
  assert.equal(M.draftValues({ ...draft, dest: 'router' }).dest, null);
  for (const bad of [{ name: '' }, { dest: 'guest' }, { ports: '0' }, { ports: '70000' }, { ports: '20-10' }, { ports: 'web' }, { proto: 'icmp' }, { dest: 'router' }, { start: '10:00', stop: '10:00' }]) {
    assert.ok(M.draftProblem({ ...draft, ...bad }), JSON.stringify(bad));
  }
  // an existing rule comes back unchanged
  const rule = M.mockFirewall('open').routers[0].rules.find(r => r.dest_port === '631');
  const again = M.draftValues(M.draftOf(rule), rule.enabled);
  for (const key of ['name', 'src', 'dest', 'target', 'proto', 'dest_ip', 'family']) assert.deepEqual(again[key], rule[key], key);
});

test('a single device is offered only from the home network', () => {
  assert.ok(M.inNetwork('192.0.2.20', ['192.0.2.1/24']));
  assert.ok(!M.inNetwork('198.51.100.20', ['192.0.2.1/24', 'fd00::1/64']));
  const op = M.deviceRule('guest', 'lan', { ip: '192.0.2.20', mac: '', name: 'Drucker' }, { guest: 'guest', lan: 'home' });
  assert.equal(op.values.name, 'Gäste zu Drucker');
  assert.deepEqual([op.values.dest_ip, op.values.proto, op.values.target], [['192.0.2.20'], ['all'], 'ACCEPT']);
});

test('which routers a change fits on', () => {
  const data = M.mockFirewall('open');
  assert.deepEqual(M.routersFor(data, { op: 'access', src: 'lan', dest: 'router', allow: true }), ['gw', 'ap1', 'ap2']);
  assert.deepEqual(M.routersFor(data, { op: 'access', src: 'iot', dest: 'wan', allow: true }), ['gw']);
  const key = data.routers[0].rules[0].key;
  assert.deepEqual(M.routersFor(data, { op: 'enable', key, on: false }), ['gw']);
});

test('the card has a switch in every row and is for administrators only', () => {
  const html = render(M.FirewallCard, M.mockFirewall('open'));
  assert.match(html, /<h2>Netze trennen \(Firewall\)<\/h2>/);
  assert.match(html, /role="switch" aria-checked="true" aria-label="Gäste dürfen ins Heimnetz"/);
  assert.match(html, /aria-label="Ausnahme Drucker für das Smart Home"/);
  assert.match(html, />Beheben</);
  assert.doesNotMatch(html, /02:00:00/, 'devices by name');
  assert.doesNotMatch(html, /aria-label="Geräte im Heimnetz dürfen an die Einstellungen/);
  assert.equal(render(M.FirewallCard, M.mockFirewall('open'), false), '');
  assert.match(render(M.FirewallCard, M.mockFirewall('safe')), /Ein einzelnes Gerät freigeben/);
});

test('a change on trial: countdown, keep and back; the switches rest', async () => {
  const html = render(M.FirewallCard, await mock('trial').load());
  assert.match(html, /Läuft auf Probe/);
  assert.match(html, /Alles gut, behalten/);
  assert.match(html, /Zurück zu den alten Regeln/);
  assert.match(html, /role="switch"[^>]*disabled/);
  assert.match(render(M.FirewallCard, await mock('done').load()), /Rückgängig machen/);
  assert.match(render(M.FirewallCard, await mock('reverted').load()), /Niemand hat „Behalten“ gedrückt/);
  assert.equal(M.leftText(125), '2:05');
  assert.equal(M.leftText(-3), '0:00');
});

test('the expert tab shows rules, forwardings, policies and differences', () => {
  const data = M.mockFirewall('open');
  const html = render(M.FirewallView, data);
  for (const text of ['Wer darf wohin', 'Regeln, in der Reihenfolge der Prüfung', 'Weiterleitungen', 'Netze und Grundeinstellung', 'Unterschiede zwischen den Routern']) assert.match(html, new RegExp(text));
  assert.match(html, /aria-label="Regel Kein Internet nachts"/);
  assert.doesNotMatch(html, /aria-label="Regel Webserver löschen"/, 'port openings are changed elsewhere');
  assert.match(html, /unter „Portfreigaben“/);
  data.differences = [{ src: 'guest', dest: 'lan', answers: { gw: true, ap1: false } }];
  assert.match(render(M.FirewallView, data), /Gäste ins Heimnetz: Wohnzimmer erlaubt, Küche gesperrt/);
});

test('the tab is offered to administrators only', () => {
  const tab = () => M.getEnterpriseTabs().some(t => t.id === 'firewall');
  M.installFirewall(M.createMockFirewallApi('open', false));
  assert.equal(tab(), false);
  M.installFirewall(M.createMockFirewallApi('open', true));
  assert.equal(tab(), true);
});
