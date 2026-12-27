// Internet pause: rows, choosing, setup texts and requests (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/pause-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export * from './PauseCard'; export * from './pauseApi';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const html = (component, props) => renderToStaticMarkup(React.createElement(component, props));
const gateway = (extra = {}) => ({ id: 'gw', name: 'Gateway', enabled: true, can_switch: true, error: null, devices: [], ...extra });
const rows = (state, extra) => html(M.DeviceRows, { gateway: gateway({ devices: [{ id: 'a', name: 'Tablet', state }], ...extra }), busy: false, onSet: noop });

test('rows: the confirmed state and only the taps that make sense', () => {
  assert.match(rows('online'), /Internet an[^]*Pausieren/);
  assert.doesNotMatch(rows('online'), />Freigeben</);
  assert.match(rows('paused'), /Internet pausiert[^]*Freigeben/);
  assert.doesNotMatch(rows('paused'), />Pausieren</);
  assert.match(rows('unknown'), /Zustand unbekannt[^]*Pausieren[^]*Freigeben/);
  assert.doesNotMatch(rows('paused', { can_switch: false }), /<button/);
});

test('choosing: chosen devices first, also when they are not connected', () => {
  const g = gateway({
    devices: [{ id: 'a', name: 'Tablet', state: 'online', mac: 'm1' }],
    candidates: [{ mac: 'm2', name: 'Handy', private_mac: true }, { mac: 'm3', name: '', private_mac: false }],
  });
  assert.deepEqual(M.choices(g).map(c => [c.mac, c.chosen]), [['m1', true], ['m2', false], ['m3', false]]);
  const page = html(M.ChooseDevices, { gateway: g, busy: false, onSave: noop });
  assert.match(page, /Gerät ohne Namen/);
  assert.doesNotMatch(page, /private MAC-Adresse/);
  const chosen = gateway({ ...g, devices: [{ id: 'b', name: 'Handy', state: 'online', mac: 'm2' }] });
  assert.match(html(M.ChooseDevices, { gateway: chosen, busy: false, onSave: noop }), /private MAC-Adresse/);
});

test('setup: key first, then both files, never an agreement without them', () => {
  const view = (question, remove = false) => html(M.SetupQuestionView, { question, remove, busy: false, onConfirmKey: noop, onAgree: noop, onCancel: noop });
  assert.match(view({ host_key: 'SHA256:x' }), /SHA256:x[^]*Schlüssel stimmt/);
  assert.doesNotMatch(view({ host_key: 'SHA256:x' }), /Ja, auf dem Router/);
  const files = [{ path: '/a', text: 'eins' }, { path: '/b', text: 'zwei' }];
  assert.match(view({ approval: 'x', files }), /\/a[^]*eins[^]*\/b[^]*zwei[^]*Ja, auf dem Router einrichten/);
  assert.match(view({ approval: 'x', files }, true), /gelöscht[^]*Ja, vom Router entfernen/);
});

test('requests and plain error texts', async () => {
  const calls = [];
  const api = M.createPauseApi(() => ({ callApi: async (...args) => { calls.push(args); return {}; } }));
  await api.overview();
  await api.set('gw', 'a', true);
  await api.choose('gw', [{ mac: 'm', name: 'n' }], false);
  await api.ask('gw', true);
  await api.confirmKey('gw', 'SHA256:x');
  await api.run('gw', 'apr');
  const base = 'openwrt_topology/internet_pause';
  assert.deepEqual(calls, [
    ['GET', base, undefined],
    ['POST', `${base}/switch`, { gateway: 'gw', device: 'a', paused: true }],
    ['POST', `${base}/devices`, { gateway: 'gw', devices: [{ mac: 'm', name: 'n' }], all_users: false }],
    ['POST', `${base}/setup`, { gateway: 'gw', step: 'request', remove: true }],
    ['POST', `${base}/setup`, { gateway: 'gw', step: 'confirm_key', fingerprint: 'SHA256:x' }],
    ['POST', `${base}/setup`, { gateway: 'gw', step: 'run', approval: 'apr' }],
  ]);
  const refused = M.createPauseApi(() => ({ callApi: async () => { throw { status_code: 409, body: { code: 'no_answer', message: 'x' } }; } }));
  await assert.rejects(refused.run('gw', 'x'), err => /unbekannt/.test(M.pauseErrorText(M.pauseErrorCode(err))));
  assert.match(M.pauseErrorText('something'), /^Das hat nicht geklappt/);
});
