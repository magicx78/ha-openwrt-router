// Holiday mode: wording, the preview and the card (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/vacation-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './vacationModel';", "export * from './vacationMock';", "export * from './vacationApi';", "export * from './VacationCard';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const card = (scenario, admin = true) => renderToStaticMarkup(
  React.createElement(M.VacationCard, { api: M.createMockVacationApi(scenario, admin), initial: M.mockVacation(scenario, admin) }));
const form = (data, full = true) => renderToStaticMarkup(
  React.createElement(M.VacationForm, { data, full, api: M.createMockVacationApi('new', true), busy: false, onStart: noop, onCancel: noop }));

test('the head fits the state', () => {
  assert.equal(M.vacationHead(M.mockVacation('new')), null);
  assert.match(M.vacationHead(M.mockVacation('on')).sub, /10\.01\.2027, 18:00/);
  assert.match(M.vacationHead(M.mockVacation('back')).title, /Willkommen/);
  const late = M.vacationHead(M.mockVacation('late'));
  assert.equal(late.tone, 'warn');
  assert.match(late.sub, /Beispiel-Gast \(AP Keller\)/);
});

test('users without rights only learn that it is on', () => {
  assert.equal(card('new', false), '');
  const html = card('on', false);
  assert.match(html, /Urlaubsmodus ist an/);
  assert.doesNotMatch(html, /<button|Beispiel-Gast/);
});

test('buttons fit the state', () => {
  assert.match(card('new'), /Urlaub vorbereiten/);
  assert.match(card('on'), /Wir sind wieder da/);
  assert.match(card('back'), /1 Internet-Ausfall/);
  assert.match(card('back'), /Gelesen/);
});

test('the first choice is the guest network and never something that is needed', () => {
  const fresh = M.mockVacation('new');
  assert.deepEqual(M.startChoice(fresh), { networks: ['Beispiel-Gast'], ports: [], notify: [], until: null });
  const ready = M.mockVacation('ready');
  ready.networks[0].blocked = 'devices';
  ready.ports[0].blocked = 'home_assistant';
  assert.deepEqual(M.startChoice(ready).networks, []);
  assert.deepEqual(M.startChoice(ready).ports, []);
  assert.equal(M.startChoice(M.mockVacation('on')).until, '2027-01-10T18:00');
});

test('the preview names what changes, what stays and the way home', () => {
  const data = M.mockVacation('ready');
  const s = M.startChoice(data);
  const out = M.changes(data, s).join('\n');
  assert.match(out, /„Beispiel-Gast“ ist aus/);
  assert.match(out, /„Spieleserver“ ist geschlossen/);
  assert.match(out, /Nachrichten an Handy/);
  assert.match(M.changes(data, { ...s, notify: [] }).join('\n'), /ohne Nachricht aufs Handy/);
  const on = M.stays(data, s).join('\n');
  assert.match(on, /Beispiel-Büro, Beispiel-Heim, Beispiel-IoT/);
  assert.match(on, /VPN bleibt an/);
  assert.equal(M.accessHint(data).tone, 'ok');
  assert.equal(M.accessHint({ ...data, vpn: 'none' }).tone, 'warn');
  assert.equal(M.accessHint({ ...data, vpn: 'problem', cloud: true }).tone, 'warn');
  assert.equal(M.accessHint({ ...data, vpn: 'none', cloud: true }).tone, 'ok');
});

test('one own network has to stay, and a chosen end needs a time', () => {
  const data = M.mockVacation('new');
  const s = M.startChoice(data);
  assert.equal(M.problemOf(data, s), null);
  assert.ok(M.problemOf(data, { ...s, networks: ['Beispiel-Büro', 'Beispiel-Heim', 'Beispiel-IoT'] }));
  assert.ok(M.problemOf(data, { ...s, until: '' }));
});

test('the form: everything the first time, only return and preview later', () => {
  const html = form(M.mockVacation('new'));
  assert.match(html, /2 WLANs bleiben immer an/);
  assert.match(html, /Kamera Hof, Rauchmelder Flur/);
  assert.match(html, /2 Freigaben bleiben offen/);
  const short = form(M.mockVacation('ready'), false);
  assert.doesNotMatch(short, /Welche WLANs/);
  assert.match(short, /Das ändert sich/);
  assert.match(short, /Auswahl ändern/);
});

test('many devices with one name are one entry', () => {
  const why = names => M.networkWhy({ blocked: 'devices', needed: names });
  assert.match(why([...Array(25).fill('Espressif'), 'Kamera Hof']), /: 25 × Espressif, Kamera Hof\.$/);
  assert.match(why(['A', 'B', 'C', 'D', 'E', 'E']), /: A, B, C, D und 2 weitere\.$/);
});

test('a refused start is explained next to the button', () => {
  const html = renderToStaticMarkup(React.createElement(M.VacationForm, {
    data: M.mockVacation('ready'), full: true, api: M.createMockVacationApi('new', true), busy: false, error: 'Geht so nicht.', onStart: noop, onCancel: noop,
  }));
  assert.ok(html.indexOf('Geht so nicht.') > html.indexOf('Das läuft weiter'));
});

test('every kind of news has a sentence', () => {
  for (const kind of ['internet', 'router_down', 'router_back', 'all_down', 'all_back', 'new_device', 'security', 'port_gone', 'ended']) {
    assert.notEqual(M.newsText({ at: 0, kind, data: {}, sent: true }), kind);
  }
});

test('the client uses the documented routes', async () => {
  const calls = [];
  const api = M.createVacationApi(() => ({ callApi: async (...a) => { calls.push(a); return {}; } }));
  const s = M.startChoice(M.mockVacation('ready'));
  await api.load(); await api.start(s); await api.stop(); await api.dismiss(); await api.test(['x']);
  assert.deepEqual(calls.map(c => `${c[0]} ${c[1]}`), [
    'GET openwrt_router/vacation', 'POST openwrt_router/vacation/start', 'POST openwrt_router/vacation/stop',
    'POST openwrt_router/vacation/dismiss', 'POST openwrt_router/vacation/test',
  ]);
  assert.deepEqual(calls[1][2], s);
});
