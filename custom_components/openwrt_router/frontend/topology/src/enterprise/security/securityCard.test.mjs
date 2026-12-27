// The Security Center in "Einfach": everyday words, no false alarm, honest about gaps (node:test, server rendered).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../../node_modules/.cache/security-card-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './securitySimple';",
        "export { SecurityCard } from './SecurityCard';",
        "export { createMockSecurityApi } from './securityMock';",
        "export { parseOverview } from './securityLogic';",
        "export { setRouterNames } from '../../utils/routerNames';",
        "export { SecurityBadge } from '../../components/SecurityBadge';",
        "export { EnterpriseView } from '../../components/EnterpriseView';",
        "export { clearEnterpriseEntry, openEnterpriseTab, registerEnterpriseTab } from '../registry';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const load = scenario => M.createMockSecurityApi(scenario).overview();
const render = (initial, admin = true) => renderToStaticMarkup(React.createElement(M.SecurityCard, {
  client: { api: () => M.createMockSecurityApi('default'), isAdmin: () => admin }, initial,
}));
const overview = over => M.parseOverview({ enabled: true, active: true, ready: true, coverage: { value: 80 }, ...over });
const incident = over => ({ id: 'sec_1', detector: 'fw_blocked', severity: 'warning', status: 'open', evidence: [], ...over });

test('only open warnings ask for something, with name and router', async () => {
  M.setRouterNames({ [`rtr_${'a1'.repeat(16)}`]: 'Wohnzimmer' });
  const o = await load('default');
  const { todo, info, checked } = M.simpleHints(o);
  assert.deepEqual(todo.map(h => h.title), ['Ein Gerät kommt nicht ins WLAN', 'Mehrmals falsches Passwort am Router']);
  assert.equal(todo[1].where, 'Gerät: Telefon Demo (192.0.2.21) · Router: Wohnzimmer');
  assert.equal(info, 1);
  assert.equal(checked, 1);
  const html = render(o);
  assert.match(html, /2 Dinge solltest du ansehen/);
  assert.match(html, /Hinweise, keine Beweise/);
  assert.equal((html.match(/>Das ist in Ordnung</g) ?? []).length, 2);
  assert.ok(!/rtr_|cli_|evidence|Segment|Indikator|Angriff/.test(html), 'no ids and no jargon');
});

test('a reader without admin rights sees no pseudonyms and no buttons', async () => {
  const html = render(await load('nonadmin'), false);
  assert.ok(!/cli_|<button/.test(html));
});

test('nothing found is only said while something is watched', async () => {
  const calm = render(await load('calm'));
  assert.match(calm, /Nichts Auffälliges/);
  assert.match(calm, /Du musst nichts tun/);
  assert.match(calm, /Zurzeit nicht geprüft werden blockierte Verbindungen und aufgerufene Internetadressen/);
  for (const [scenario, text] of [['empty', /Noch keine Daten/], ['notready', /noch nicht bereit/], ['off', /Die Überwachung ist aus/]]) {
    const html = render(await load(scenario));
    assert.match(html, text);
    assert.ok(!/Nichts Auffälliges/.test(html), scenario);
  }
});

test('switching on needs one press, only for administrators', async () => {
  const off = await load('off');
  assert.match(render(off), /Überwachung einschalten/);
  const reader = render(off, false);
  assert.ok(!/<button/.test(reader));
  assert.match(reader, /Ein Administrator kann sie einschalten/);
});

test('critical first, attempts from the internet weigh more, unknown detectors stay readable', () => {
  const o = overview({ incidents: [
    incident({ id: 'sec_a', last_seen: 9 }),
    incident({ id: 'sec_b', severity: 'critical', detector: 'vlan_segmentation_drift', last_seen: 1 }),
    incident({ id: 'sec_c', detector: 'admin_login_repeat', evidence: ['from_internet=True'], last_seen: 5 }),
    incident({ id: 'sec_d', detector: 'constructor', last_seen: 2 }),
  ] });
  const { todo } = M.simpleHints(o);
  assert.deepEqual(todo.map(h => h.id), ['sec_b', 'sec_a', 'sec_c', 'sec_d']);
  assert.equal(M.securityHead(o).tone, 'bad');
  assert.match(todo[2].advice, /von außen erreichbar/);
  assert.equal(todo[3].title, 'Etwas Ungewöhnliches ist aufgefallen');
});

test('the shield on a node: only for open hints, a button only with a target', () => {
  const html = props => renderToStaticMarkup(React.createElement(M.SecurityBadge, props));
  assert.equal(html({}), '');
  assert.match(html({ hints: { critical: 0, warning: 1 } }), /^<span .*1 offener Sicherheitshinweis/);
  assert.match(html({ hints: { critical: 1, warning: 1 }, onOpen() {} }), /^<button .*--critical.*2 offene Sicherheitshinweise/);
});

test('an address of no known device is no "Gerät"', () => {
  const hint = client => M.simpleHint({ id: 'x', detector: 'admin_login_public', severity: 'warning', status: 'open', evidence: [], client, clientName: null, routerId: null }, []);
  assert.equal(hint('203.0.113.9').where, 'Adresse: 203.0.113.9');
  assert.equal(hint('2001:db8::9').where, 'Adresse: 2001:db8::9');
  assert.equal(hint('02:00:00:00:00:21').where, 'Gerät: 02:00:00:00:00:21');
});

test('opening the Security Center from outside starts Enterprise on that tab, once', () => {
  const entry = { tab: 'zz-security', objectType: null, objectId: null, versionId: null, routerId: null };
  const Tab = text => () => React.createElement('p', null, text);
  M.registerEnterpriseTab({ id: 'aa-first', title: 'First', order: -2, component: Tab('first content') });
  M.registerEnterpriseTab({ id: 'zz-security', title: 'Second', order: 99, component: Tab('second content') });
  assert.match(renderToStaticMarkup(React.createElement(M.EnterpriseView)), /first content/);
  assert.equal(M.openEnterpriseTab(entry), true);
  assert.match(renderToStaticMarkup(React.createElement(M.EnterpriseView)), /second content/);
  M.clearEnterpriseEntry('zz-security');
  assert.match(renderToStaticMarkup(React.createElement(M.EnterpriseView)), /first content/);
});
