// New devices: wording, the three answers and the card (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/newcomers-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './newModel';", "export * from './newMock';", "export * from './newApi';", "export * from './NewDevicesCard';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const el = (type, props) => renderToStaticMarkup(React.createElement(type, props));
const card = (data, more = {}) => el(M.NewDevicesCard, { api: M.createMockNewApi('default'), initial: data, ...more });
const row = (data, id, step = null, more = {}) => el(M.OpenRow, {
  d: data.devices.find(d => d.id === id), data, busy: false, step, askMine: false, onStep: noop, decide: noop, ...more,
});

test('only a stranger or a refused device in the net asks for attention', () => {
  const data = M.mockNew();
  assert.equal(M.newHead(data).tone, 'warn');
  assert.match(M.newHead(data).title, /^3 neue Geräte/);
  const only = id => ({ ...data, devices: data.devices.filter(d => d.id === id) });
  assert.match(M.newHead(only('d1')).title, /^1 neues Gerät/);
  assert.equal(M.newHead(M.mockNew('quiet')).tone, 'unknown'); // a guess is neither an alarm nor an all-clear
  assert.match(M.newHead(only('d6')).title, /nicht erlaubtes Gerät/);
  assert.equal(M.newHead({ ...data, devices: M.mockNew('block').devices.filter(d => d.id === 'd6') }).tone, 'ok');
  assert.equal(M.newHead({ ...data, devices: [] }).tone, 'ok');
  assert.equal(M.newHead(M.mockNew('off')), null);
});

test('the answers fit the device', () => {
  const data = M.mockNew('block');
  assert.match(row(data, 'd1'), />Erlauben<.*>Gäste-WLAN<.*>Sperren</s);
  assert.doesNotMatch(row(data, 'd3'), /Gäste-WLAN/); // a cable has no other Wi-Fi
  const own = row(data, 'd4');
  assert.match(own, /das du gerade benutzt/);
  assert.doesNotMatch(own, /Sperren/);
  assert.equal(row(data, 'd4', 'block').includes('Internet sperren'), false);
  assert.match(row(data, 'd2'), /Der Name passt zu „Annas Handy“\. Das ist eine Vermutung.*Ja, das ist es/s);
  assert.match(row(M.mockNew(), 'd1'), />Nur vermerken</);
});

test('each step says what does not happen', () => {
  const block = row(M.mockNew('block'), 'd1', 'block');
  assert.match(block, /kein Internet mehr/);
  assert.match(block, /Im Heimnetz bleibt das Gerät/);
  const noted = row(M.mockNew(), 'd1', 'block');
  assert.match(noted, /Es bleibt verbunden und hat weiter Internet/);
  assert.match(noted, /Ändere das WLAN-Passwort/);
  assert.match(row(M.mockNew(), 'd3', 'block'), /Netzwerkkabel/);
  assert.match(row(M.mockNew(), 'd1', 'guest'), /das kann kein Router.*kennt das Passwort/s);
});

test('from outside the house blocking needs one more yes', () => {
  const html = row(M.mockNew('outside'), 'd1', 'block', { askMine: true });
  assert.match(html, /nicht das Gerät, das ich gerade benutze/);
  assert.match(html, /disabled=""[^>]*>Internet sperren/);
});

test('the state is what the router confirmed, never more', () => {
  const d = { ...M.mockNew().devices[0], state: 'blocked' };
  assert.match(M.stateText({ ...d, internet_off: null }), /Bestätigung des Routers fehlt/);
  assert.match(M.stateText({ ...d, internet_off: false }), /noch im Heimnetz/);
  assert.match(M.stateText({ ...d, internet_off: true, here: false }), /^Internet gesperrt, vom Router bestätigt$/);
  assert.match(M.stateText({ ...d, state: 'guest' }), /noch im Heimnetz/);
});

test('names people understand', () => {
  const d = { ...M.mockNew().devices[0], name: null };
  assert.match(M.deviceName(d), /vermutlich ein Handy/);
  assert.equal(M.deviceName({ ...d, private: false, vendor: 'Beispiel GmbH' }), 'Gerät von Beispiel GmbH');
  assert.equal(M.deviceName({ ...d, private: false, vendor: null }), 'Gerät ohne Namen');
  const noon = new Date(2026, 11, 28, 12, 0);
  assert.match(M.whenText(noon.getTime() / 1000, noon), /^heute 12:00/);
  assert.doesNotMatch(M.whenText(noon.getTime() / 1000 - 90000, noon), /heute/);
});

test('a tapped message leads to its device and answer', () => {
  assert.equal(M.focusOf(''), null);
  assert.deepEqual(M.focusOf('?new=d1&do=block'), { id: 'd1', step: 'block' });
  assert.deepEqual(M.focusOf('?new=d1&do=allow'), { id: 'd1', step: null }); // never without a tap in the panel
  assert.match(card(M.mockNew(), { focus: { id: 'weg', step: null } }), /nicht mehr in der Liste/);
  assert.doesNotMatch(card(M.mockNew(), { focus: { id: 'list', step: null } }), /nicht mehr in der Liste/);
});

test('off explains itself, on has a way back', () => {
  assert.match(card(M.mockNew('off')), /Ab Werk ist das aus.*Einrichten/s);
  const on = card(M.mockNew());
  assert.match(on, /Ausschalten/);
  assert.match(on, /Zurücknehmen/);
  const form = el(M.SettingsForm, { data: { ...M.mockNew('off'), phones: [] }, busy: false, onSave: noop, onCancel: noop });
  assert.match(form, /Installiere die App/);
});

test('the client uses the documented routes', async () => {
  const calls = [];
  const api = M.createNewApi(() => ({ callApi: async (...a) => { calls.push(a); return {}; } }));
  await api.load();
  await api.save({ enabled: true, strict: false, phones: ['p1'] });
  await api.decide('d1', 'allow', { name: 'X' });
  await api.test();
  assert.deepEqual(calls.map(c => c.slice(0, 2)), [
    ['GET', 'openwrt_router/new_devices'], ['POST', 'openwrt_router/new_devices/settings'],
    ['POST', 'openwrt_router/new_devices/decide'], ['POST', 'openwrt_router/new_devices/test'],
  ]);
  assert.deepEqual(calls[2][2], { id: 'd1', decision: 'allow', name: 'X' });
});

// ── What is proven and what is only assumed (case D) ─────────────────────

test('D: a guess by the name is no "no strange device"', () => {
  const data = M.mockNew();
  const guessed = { ...data, devices: data.devices.filter(d => d.id === 'd2') };
  const head = M.newHead(guessed);
  assert.equal(head.title, 'Möglicherweise ein bekanntes Gerät: bitte prüfen');
  assert.notEqual(head.tone, 'ok', 'no green tick for an assumption');
  assert.notEqual(head.tone, 'warn', 'and no alarm: the phone was not asked either');
  assert.match(head.sub, /Vermutung, kein Beweis/);
  assert.doesNotMatch(card(guessed), /Kein fremdes Gerät/);
  const two = { ...data, devices: [guessed.devices[0], { ...guessed.devices[0], id: 'd9' }] };
  assert.match(M.newHead(two).title, /^2 Geräte sind möglicherweise bekannt/);
  // nothing open at all: that sentence stays
  assert.equal(M.newHead({ ...data, devices: [] }).title, 'Kein unbekanntes Gerät');
});

test('D: "gesperrt" needs the word of the router', () => {
  const d = more => ({ ...M.mockNew().devices[0], state: 'blocked', here: true, ...more });
  assert.equal(M.stateText(d({ internet_off: null })), 'Sperre angefordert, Bestätigung des Routers fehlt');
  assert.doesNotMatch(M.stateText(d({ internet_off: null })), /^Gesperrt/);
  // confirmed: the Internet is cut, the home network is not
  assert.match(M.stateText(d({ internet_off: true })), /^Internet gesperrt, vom Router bestätigt\. Im Heimnetz ist es weiter erreichbar$/);
  assert.equal(M.stateText(d({ internet_off: true, here: false })), 'Internet gesperrt, vom Router bestätigt');
  // without the pause: a note, no block
  assert.match(M.stateText(d({ internet_off: false })), /^Nur vermerkt, nicht gesperrt/);
  // a QR code proves no move
  assert.match(M.stateText(d({ state: 'guest', here: false })), /Wechsel ist nicht geprüft/);
  assert.match(M.stateText(d({ state: 'guest' })), /noch im Heimnetz/);
});

test('D: without the pause the answer says that it only takes a note', () => {
  assert.equal(M.blockLabel(false), 'Nur vermerken');
  assert.equal(M.blockLabel(true), 'Sperren');
  const step = row(M.mockNew(), 'd1', 'block');
  assert.match(step, /nur als nicht erlaubt vermerkt/);
  assert.match(step, /Gesperrt wird nichts/);
  assert.match(step, />Nur vermerken</);
  assert.doesNotMatch(step, />Sperren<|>Internet sperren</);
  assert.match(card(M.mockNew('off')), /Gäste-WLAN oder Nur vermerken\?/);
});
