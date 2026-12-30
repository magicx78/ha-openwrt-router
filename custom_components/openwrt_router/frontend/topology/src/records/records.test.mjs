// Device records: names, search, form and list (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/records-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './recordModel';",
        "export * from './recordApi';",
        "export * from './RecordForm';",
        "export * from './KnownDevices';",
        "export * from './WakeButton';",
        "export { createMockRecordApi } from './recordMock';",
        "export { MOCK_DATA } from '../mockData';",
        "export { adaptSnapshot, adaptPortStat, TopologyFetchError } from '../api';",
        "export { SimpleView } from '../simple/SimpleView';",
        "export { matchesDevice } from '../simple/simpleModel';",
        "export { deviceRows, searchDevices } from '../cards/cardModel';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const PC = '00:00:5e:00:53:21';
const known = (extra = {}) => ({
  mac: PC, ha_name: null, hostname: null, ip: null, manufacturer: null, vendor: null,
  random_mac: false, link: null, router: null, record: null, ...extra,
});
const record = { name: 'PC Büro', kind: 'computer', owner: 'Test', note: 'unter dem Tisch' };
const h = React.createElement;

test('the kinds are those of the backend', () => {
  const python = readFileSync(join(here, '../../../../device_records.py'), 'utf8');
  const block = /KINDS: Final = \(([^)]*)\)/.exec(python)[1];
  assert.deepEqual(M.KINDS.map(k => k[0]), [...block.matchAll(/"(\w+)"/g)].map(m => m[1]));
  for (const [name, value] of Object.entries(M.LIMITS)) {
    assert.match(python, new RegExp(`${name.toUpperCase()}_MAX: Final = ${value}\\b`));
  }
});

test('own name, then host name, then manufacturer', () => {
  assert.equal(M.knownName(known({ ha_name: 'PC Büro', hostname: 'x' })), 'PC Büro');
  assert.equal(M.knownName(known({ hostname: 'x', vendor: 'V' })), 'x');
  assert.equal(M.knownName(known({ vendor: 'V' })), 'V …53:21');
});

test('search finds owner, note, kind and a MAC in every notation', () => {
  const list = [known({ record, ha_name: 'PC Büro' }), known({ mac: '02:00:00:00:00:23', hostname: 'anderes' })];
  for (const q of ['büro', 'tisch', 'computer test', '00-00-5E-00-53-21', '00005e005321']) {
    assert.deepEqual(M.findKnown(list, q).map(d => d.mac), [PC], q);
  }
  assert.equal(M.findKnown(list, '', new Set([PC])).length, 1);
});

test('devices that are there come first', () => {
  const list = [known({ mac: 'a', hostname: 'a' }), known({ mac: 'b', hostname: 'b', link: 'cable' })];
  assert.deepEqual(M.findKnown(list, '').map(d => d.mac), ['b', 'a']);
});

test('record reaches clients, ports and cards; the kind decides the icon', () => {
  const data = M.adaptSnapshot({
    generated_at: '2026-12-27T10:00:00Z', edges: [], interfaces: [], clients: [], meta: {},
    nodes: [
      { id: 'gw', type: 'router', label: 'gw', attributes: { role: 'gateway' } },
      { id: 'c1', type: 'client', label: 'iphone', attributes: { mac: PC, hostname: 'iphone', ha_name: 'PC Büro', ha_name_source: 'record', record, ap_mac: 'gw' } },
    ],
  });
  const c = data.clients[0];
  assert.deepEqual([c.name, c.haNameSource, c.category, c.record.owner], ['PC Büro', 'record', 'laptop', 'Test']);
  assert.ok(M.matchesDevice(c, 'tisch'));
  assert.equal(M.searchDevices(M.deviceRows(data), 'tisch').length, 1);
  const port = M.adaptPortStat({ name: 'lan1', up: true, connected_devices: [{ mac: PC, name: 'PC Büro', record }] });
  assert.equal(port.connectedDevices[0].record.note, 'unter dem Tisch');
});

test('only administrators get the button', () => {
  const edit = admin => renderToStaticMarkup(h(M.RecordProvider, { value: { isAdmin: () => admin } },
    h(M.RecordEdit, { mac: PC, record, shownName: 'x' })));
  assert.match(edit(true), /Name und Notiz ändern/);
  assert.equal(edit(false), '');
});

test('the form starts with what is entered and says where it goes', () => {
  const form = (mac, r) => renderToStaticMarkup(h(M.RecordForm, { api: {}, mac, record: r, shownName: 'desktop-1', onClose() {} }));
  const html = form(PC, record);
  assert.match(html, /value="PC Büro"/);
  assert.match(html, /<option value="computer" selected="">/);
  assert.match(html, /nicht auf den Routern/);
  assert.doesNotMatch(html, /private Adresse/);
  assert.match(form('02:00:00:00:00:23', null), /placeholder="desktop-1"[\s\S]*private Adresse/);
});

test('"I know this device": offered only while the Security Center says so', () => {
  const html = trust => renderToStaticMarkup(h(M.TrustChoice, { trust, checked: false, onChange() {} }));
  for (const t of ['new', 'unrecognized', 'suspicious']) assert.match(html(t), /type="checkbox"[\s\S]*Ich kenne dieses Gerät/, t);
  assert.doesNotMatch(html('known'), /checkbox/);
  assert.match(html('known'), /als bekannt bestätigt/);
  assert.doesNotMatch(html('quarantined'), /checkbox/);
  assert.equal(html(null), '');
  assert.equal(html('later_state'), '');
});

test('list: connection in words, cut lists say so', () => {
  const html = renderToStaticMarkup(h(M.KnownList, {
    answer: { can_edit: false, total: 5, devices: [known({ link: 'cable', record: { name: 'PC Büro', kind: 'computer' }, ha_name: 'PC Büro' })] },
    query: '', expert: true, onSaved() {},
  }));
  assert.match(html, /PC Büro/);
  assert.match(html, /Kabel/);
  assert.match(html, /höchstens 1 von 5/);
  assert.doesNotMatch(html, /Besitzer|Notiz/);
});

test('saving sends every field and reloads; a refusal does not', async () => {
  const calls = [];
  let saved = 0;
  const hass = { user: { is_admin: true }, callApi: async (...a) => { calls.push(a); return {}; } };
  await M.createRecordApi(() => hass, () => { saved++; }).save(PC, M.inputOf(record));
  assert.deepEqual(calls[0], ['POST', 'openwrt_router/devices/record', { mac: PC, ...record }]);
  assert.equal(saved, 1);
  const bad = { callApi: async () => { throw { status_code: 403 }; } };
  await assert.rejects(M.createRecordApi(() => bad, () => { saved++; }).save(PC, M.inputOf(null)));
  assert.equal(saved, 1);
  assert.match(M.saveErrorText(new M.TopologyFetchError('x', 403)), /Administratoren/);
});

test('"Einfach" shows kind, owner and note of a device', () => {
  const data = { ...M.MOCK_DATA, clients: [{ ...M.MOCK_DATA.clients[0], name: 'PC Büro', record }] };
  const html = renderToStaticMarkup(h(M.SimpleView, { data, onViewChange() {}, onOpenExpert() {} }));
  assert.match(html, /<dt>Besitzer<\/dt><dd>Test<\/dd>/);
  assert.match(html, /unter dem Tisch/);
});

test('only administrators can wake, and only what can be woken', () => {
  const button = (admin, d) => renderToStaticMarkup(h(M.RecordProvider, { value: { isAdmin: () => admin } }, h(M.WakeButton, { device: d })));
  assert.match(button(true, known({ link: 'cable' })), /Aufwecken/);
  assert.match(button(true, known()), /Aufwecken/);
  assert.equal(button(false, known()), '');
  assert.equal(button(true, known({ link: 'wifi' })), '');
  assert.equal(button(true, known({ random_mac: true })), '');
});

test('waking: the answer never promises that the device is awake', async () => {
  const calls = [];
  const hass = { callApi: async (...a) => { calls.push(a); return { near: false }; } };
  const answer = await M.createRecordApi(() => hass, () => assert.fail('no reload')).wake(PC);
  assert.deepEqual(calls, [['POST', 'openwrt_router/devices/wake', { mac: PC }]]);
  assert.match(M.wakeText(answer), /anderen Netz/);
  for (const near of [true, null]) assert.match(M.wakeText({ near }), /gesendet.*Wake-on-LAN/);
  assert.match(M.wakeErrorText(new M.TopologyFetchError('x', 403)), /Administratoren/);
});
