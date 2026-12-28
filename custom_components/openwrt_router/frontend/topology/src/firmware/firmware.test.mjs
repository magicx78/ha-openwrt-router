// Router updates: wording, choices and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/firmware-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './firmwareModel';",
        "export * from './firmwareMock';",
        "export { createFirmwareApi } from './firmwareApi';",
        "export * from './FirmwareUpdates';",
        "export { installFirmware } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const html = (view, props) => renderToStaticMarkup(React.createElement(M[view], props));
const text = markup => markup.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const card = (state, admin = true) => html('FirmwareCard', { api: M.createMockFirmwareApi('default', 1, admin), initial: state });
const buttons = markup => [...markup.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map(m => ({ off: m[0].includes('disabled=""'), text: m[1] }));
const item = (more = {}) => ({ entry_id: 'e1', title: 'Flur', installed: '25.12.1', target: '25.12.7', error: null, lost: [], detail: '', ...more });
const run = (state, steps, more = {}) => ({
  backup: true, started_at: 0, finished_at: null, state, stopping: false, ...more,
  items: steps.map(([step, reason = null], i) => ({ entry_id: `e${i}`, title: `R${i}`, installed: 'a', target: 'b', step, since: null, failed_at: null, reason, detail: '' })),
});

test('one button for each router with an update, and one for all', () => {
  const markup = card(M.MOCK_FIRMWARE);
  assert.match(text(markup), /3 von 5 Routern haben ein Update/);
  assert.deepEqual(buttons(markup).map(b => b.text), ['Alle 3 Router aktualisieren', 'Aktualisieren', 'Aktualisieren', 'Aktualisieren']);
  assert.ok(buttons(markup).every(b => !b.off));
  assert.match(text(markup), /Router Labor OpenWrt SNAPSHOT\. Läuft mit einer Vorabversion/);
});

test('the backup is on; switching it off says what that means', () => {
  assert.match(card(M.MOCK_FIRMWARE), /type="checkbox" checked=""/);
  const noop = () => {};
  assert.doesNotMatch(html('BackupChoice', { on: true, disabled: false, onChange: noop }), /Ohne Backup/);
  assert.match(html('BackupChoice', { on: false, disabled: false, onChange: noop }), /Ohne Backup.*von Hand neu einrichten/);
});

test('locked: everything is shown, nothing can be pressed', () => {
  const markup = card({ ...M.MOCK_FIRMWARE, released: false });
  assert.match(text(markup), /Noch gesperrt/);
  assert.ok(buttons(markup).length === 4 && buttons(markup).every(b => b.off));
  assert.match(markup, /type="checkbox" disabled=""/);
});

test('first runs: one router is open, the backup cannot be switched off', () => {
  const routers = M.MOCK_FIRMWARE.routers.map(r => (r.blocked === null && r.entry_id !== 'e2' ? { ...r, blocked: 'not_released' } : r));
  const markup = card({ ...M.MOCK_FIRMWARE, trial: true, routers });
  assert.match(text(markup), /3 von 5 Routern haben ein Update.*Erster Einsatz.*nur mit Backup/);
  assert.deepEqual(buttons(markup).map(b => [b.text, b.off]), [['Aktualisieren', false]]);
  assert.match(text(markup), /Update vorhanden, noch nicht freigegeben/);
  assert.match(markup, /type="checkbox" disabled="" checked=""/);
});

test('first runs are over: no hint at a button that is not there', () => {
  const routers = M.MOCK_FIRMWARE.routers.map(r => (r.blocked === null ? { ...r, blocked: 'not_released' } : r));
  const out = text(card({ ...M.MOCK_FIRMWARE, trial: true, routers }));
  assert.match(out, /3 von 5 Routern haben ein Update.*Hier gerade nicht möglich/);
  assert.doesNotMatch(out, /Erster Einsatz|Knopf „Aktualisieren“/);
});

test('too little memory: says why and that no later version changes it', () => {
  const routers = M.MOCK_FIRMWARE.routers.map(r => (r.blocked === null ? { ...r, blocked: r.entry_id === 'e4' ? 'no_memory' : 'current' } : r));
  const markup = card({ ...M.MOCK_FIRMWARE, trial: true, routers });
  assert.match(text(markup), /1 von 5 Routern hat ein Update.*nicht per Klick.*zu wenig Arbeitsspeicher.*nur von Hand/);
  assert.doesNotMatch(text(markup), /noch nicht freigegeben|spätere/);
  assert.deepEqual(buttons(markup), []);
});

test('only administrators get the card and the tab', () => {
  assert.equal(card(M.MOCK_FIRMWARE, false), '');
  assert.doesNotMatch(html('FirmwareTab', { api: M.createMockFirmwareApi('default', 1, false), initial: M.MOCK_FIRMWARE }), /<button/);
  const tab = M.getEnterpriseTabs().find(t => t.id === 'firmware');
  assert.equal(tab?.isAvailable() ?? false, false);
  M.installFirmware(M.createMockFirmwareApi('default', 1, false));
  assert.equal(M.getEnterpriseTabs().some(t => t.id === 'firmware' && t.isAvailable()), false);
  M.installFirmware(M.createMockFirmwareApi());
  assert.equal(M.getEnterpriseTabs().some(t => t.id === 'firmware' && t.isAvailable()), true);
});

test('the confirmation names order, loss, time, backup and what leaves the house', () => {
  const props = { sending: false, onStart: () => {}, onPrepare: () => {}, onCancel: () => {} };
  const check = { backup: false, state: 'ready', reason: null, approval_id: 'x', items: [item({ title: 'Garten' }), item({ lost: ['/root/x'] }), item({ title: 'Labor', error: 'no_owut' })] };
  const got = text(html('CheckPanel', { check, ...props }));
  assert.match(got, /2 Router können aktualisiert werden/);
  assert.match(got, /Garten.*Flur.*1 eigene Datei geht verloren.*\/root\/x.*Labor.*geht nicht.*owut/);
  assert.match(got, /10 bis 40 Minuten.*Hauptrouter kommt zuletzt.*Es wird kein Backup gemacht.*Gerätemodell.*Jetzt 2 Router aktualisieren/);
  const none = html('CheckPanel', { check: { ...check, approval_id: null, items: [item({ error: 'unreachable' })] }, ...props });
  assert.deepEqual(buttons(none).map(b => b.text), ['Schließen']);
  assert.deepEqual(buttons(html('CheckPanel', { check: { ...check, state: 'running', approval_id: null }, ...props })), []);
});

test('a missing owut has its own button; nothing is installed without it', async () => {
  const props = { sending: false, onStart: () => {}, onPrepare: () => {}, onCancel: () => {} };
  const check = { backup: true, state: 'ready', reason: null, approval_id: null, items: [item({ error: 'no_owut' })] };
  assert.deepEqual(buttons(html('CheckPanel', { check, ...props })).map(b => b.text), ['„owut“ installieren und neu prüfen', 'Schließen']);
  const running = more => text(html('CheckPanel', { check: { ...check, state: 'running', ...more }, ...props }));
  assert.match(running({}), /noch nichts geändert/);
  assert.match(running({ prepare: true }), /„owut“ fehlt, wird es installiert/);
});

test('a run shows where it is, and why it ended', () => {
  const view = r => html('RunPanel', { run: r, sending: false, onStop: () => {}, onDismiss: () => {} });
  const going = view(run('running', [['done'], ['restarting'], ['waiting']]));
  assert.match(text(going), /Update läuft: 1 von 3 Routern fertig.*Fertig.*Startet neu\. Bitte nicht ausschalten!.*Wartet.*Anhalten/);
  assert.match(going, /<progress value="5" max="6"/);
  const broken = text(view(run('failed', [['done'], ['failed', 'not_back'], ['skipped', 'failed']])));
  assert.match(broken, /Abgebrochen: 1 von 3 Routern aktualisiert.*nicht zurückgemeldet.*Nicht begonnen, weil vorher etwas schiefging/);
  assert.doesNotMatch(broken, /Anhalten/);
  assert.match(text(view(run('done', [['done'], ['done']]))), /Alle 2 Router sind aktualisiert/);
  assert.deepEqual(M.progress('building', false), { done: 2, total: 5 });
  assert.equal(M.progress('waiting', true), null);
});

test('every code of the backend has a German text', () => {
  const read = name => readFileSync(join(here, '../../../../', name), 'utf8');
  const codes = new Set();
  for (const m of read('firmware_engine.py').matchAll(/FirmwareError\(\s*"(\w+)"/g)) codes.add(m[1]);
  for (const m of read('firmware_shell.py').matchAll(/\bfail (\w+)/g)) codes.add(m[1]);
  for (const code of ['host_key', 'host_key_pending', 'not_polled', 'no_internet', 'repair_running', 'interrupted', 'failed']) codes.add(code);
  codes.delete('refused');
  assert.ok(codes.size > 25);
  for (const code of codes) assert.doesNotMatch(M.reasonText(code), /Unerwartet/, code);
  assert.match(M.reasonText('x'), /Unerwarteter Fehler \(x\)/);
  for (const m of read('firmware_model.py').matchAll(/^BLOCK_\w+: Final = "(\w+)"/gm)) assert.notEqual(M.blockedText(m[1]), 'Version nicht geprüft', m[1]);
});

test('requests: one GET, three POST with exactly these bodies', async () => {
  const calls = [];
  const hass = { user: { is_admin: true }, callApi: async (...args) => { calls.push(args); return {}; } };
  const api = M.createFirmwareApi(() => hass);
  await api.load();
  await api.check(['e1'], false);
  await api.start('apr');
  await api.stop();
  await api.dismiss();
  assert.deepEqual(calls, [
    ['GET', 'openwrt_router/firmware', undefined],
    ['POST', 'openwrt_router/firmware/check', { routers: ['e1'], backup: false }],
    ['POST', 'openwrt_router/firmware/start', { approval_id: 'apr' }],
    ['POST', 'openwrt_router/firmware/stop', {}],
    ['POST', 'openwrt_router/firmware/stop', { dismiss: true }],
  ]);
});

test('sign of the line in "Einfach"', () => {
  const only = blocked => M.headTone({ ...M.MOCK_FIRMWARE, run: null, check: null, routers: [{ ...M.MOCK_FIRMWARE.routers[0], blocked }] });
  assert.equal(only('current'), 'ok');
  assert.equal(only(null), 'warn');
  assert.equal(only('not_released'), 'warn');
  assert.equal(only('offline'), null);
  assert.equal(M.headTone({ ...M.MOCK_FIRMWARE, run: null, check: null, routers: [] }), null);
  // the real panel, 2026-12-28: an answered check left the line without sign and state
  const one = { ...M.MOCK_FIRMWARE, routers: [{ ...M.MOCK_FIRMWARE.routers[0], blocked: null }] };
  assert.equal(M.headTone({ ...one, run: null, check: { items: [], backup: true } }), 'warn');
  const run = state => ({ state, stopping: false, backup: true, items: [] });
  assert.equal(M.headTone({ ...one, check: null, run: run('done') }), 'warn');
  assert.equal(M.headTone({ ...one, check: null, run: run('running') }), null);
});

test('headline without updates', () => {
  const only = blocked => M.headline({ ...M.MOCK_FIRMWARE, routers: [{ ...M.MOCK_FIRMWARE.routers[0], blocked }] });
  assert.equal(only('current'), 'Alle Router sind aktuell.');
  assert.match(only('snapshot'), /kein Update/);
});
