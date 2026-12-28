// Wi-Fi night rest: wording, warnings and the card (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/night-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './nightModel';", "export * from './nightMock';", "export * from './nightApi';", "export * from './NightRestCard';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const card = (scenario, admin = true) => renderToStaticMarkup(
  React.createElement(M.NightRestCard, { api: M.createMockNightApi(scenario, admin), initial: M.mockNight(scenario, admin) }));
const form = data => renderToStaticMarkup(React.createElement(M.NightForm, { data, busy: false, onSave: noop, onCancel: noop }));

test('the state is one sentence, and only a late morning asks for attention', () => {
  assert.equal(M.nightHead(M.mockNight('off')), null);
  assert.match(M.nightHead(M.mockNight('waiting')).title, /von 23:00 bis 06:00 Uhr/);
  assert.match(M.nightHead(M.mockNight('resting')).title, /bis 06:00 Uhr/);
  assert.match(M.nightHead(M.mockNight('skipped')).title, /bleibt das WLAN an/);
  const late = M.nightHead(M.mockNight('late'));
  assert.equal(late.tone, 'warn');
  assert.match(late.sub, /Beispiel-Gast \(AP Keller\)/);
  const soon = { ...M.mockNight('waiting'), waking: [{ ssid: 'x', router: 'y', late: false }] };
  assert.equal(M.nightHead(soon).tone, 'ok');
});

test('users without rights see the state and no buttons; off shows them nothing', () => {
  assert.equal(card('off', false), '');
  const html = card('waiting', false);
  assert.match(html, /Nachtruhe von 23:00/);
  assert.doesNotMatch(html, /<button/);
});

test('buttons fit the state', () => {
  assert.match(card('off'), /Einrichten/);
  assert.doesNotMatch(card('off'), /Nachtruhe ausschalten/);
  assert.match(card('waiting'), /Nachtruhe ausschalten/);
  assert.doesNotMatch(card('waiting'), /nur für diese Nacht/);
  assert.match(card('resting'), /nur für diese Nacht/);
  assert.match(card('skipped'), /doch jetzt beginnen/);
});

test('the form starts with the guest network, never with a blocked one', () => {
  const data = M.mockNight('off');
  assert.deepEqual(M.startSettings(data).networks, ['Beispiel-Gast']);
  data.networks[0].blocked = 'uplink';
  assert.deepEqual(M.startSettings(data).networks, []);
  // chosen before: nothing is added
  assert.deepEqual(M.startSettings(M.mockNight('waiting')).networks, ['Beispiel-Gast']);
  const html = form(M.mockNight('off'));
  assert.match(html, /Darüber ist ein Router/);
  assert.equal((html.match(/disabled=""/g) ?? []).length, 1);
});

test('devices that work at night and the own device need a yes', () => {
  const data = M.mockNight('off');
  const s = { ...M.startSettings(data) };
  assert.equal(M.needsConfirm(data, s), false);
  assert.equal(M.needsConfirm(data, { ...s, networks: ['Beispiel-IoT'] }), true);
  const [iot] = M.nightWarnings(data.networks[2]);
  assert.match(iot, /Kamera Hof, Rauchmelder Flur/);
  assert.match(M.nightWarnings(data.networks[1])[1], /Dein Gerät/);
  const many = { ...data.networks[2], night_devices: Array.from({ length: 7 }, (_, i) => ({ name: `G${i}`, why: 'vendor' })) };
  assert.match(M.nightWarnings(many)[0], /G4 und 2 weitere/);
  const html = form({ ...data, networks: data.networks.map(n => ({ ...n, selected: n.ssid === 'Beispiel-IoT' })) });
  assert.match(html, /Ich weiß, dass diese Geräte/);
  assert.match(html, /<button[^>]*disabled=""[^>]*>Nachtruhe einschalten/);
});

test('incomplete settings are named', () => {
  const s = M.startSettings(M.mockNight('waiting'));
  assert.equal(M.problemOf(s), null);
  for (const bad of [{ networks: [] }, { days: [] }, { start: '' }, { end: s.start }]) assert.ok(M.problemOf({ ...s, ...bad }));
});

test('the client uses the documented routes', async () => {
  const calls = [];
  const api = M.createNightApi(() => ({ callApi: async (...a) => { calls.push(a); return {}; } }));
  await api.load();
  const s = M.startSettings(M.mockNight('waiting'));
  await api.save(s, true);
  await api.skip(true);
  assert.deepEqual(calls.map(c => c.slice(0, 2)), [
    ['GET', 'openwrt_router/night_rest'], ['POST', 'openwrt_router/night_rest/settings'], ['POST', 'openwrt_router/night_rest/skip'],
  ]);
  assert.deepEqual(calls[1][2], { ...s, confirmed: true });
});

test('the tab is never empty: without a night rest a normal user reads why', () => {
  const data = M.mockNight('off', false);
  const render = always => renderToStaticMarkup(React.createElement(M.NightRestCard, { api: M.createMockNightApi('off', false), initial: data, always }));
  assert.equal(render(false), '');
  assert.match(render(true), /Einrichten kann sie nur ein Administrator/);
  assert.doesNotMatch(render(true), /<button/);
});
