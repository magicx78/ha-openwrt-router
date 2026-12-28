// Wi-Fi password: rules, wording and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/wifipass-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './wifiPassModel';",
        "export * from './wifiPassMock';",
        "export { createWifiPassApi } from './wifiPassApi';",
        "export * from './WifiPassword';",
        "export { installWifiPass } from './register';",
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
const card = (state, admin = true) => html('WifiPasswordCard', { api: M.createMockWifiPassApi('default', 1, admin), initial: state });
const noop = () => {};
const panel = (run, more = {}) => html('RunPanel', { run, password: '', offline: false, sending: false, onSkip: noop, onDismiss: noop, ...more });
const withStates = (...states) => M.mockRun().routers.map((r, i) => ({ ...r, ...(typeof states[i] === 'string' ? { state: states[i] } : states[i]) }));

test('what a password may be', () => {
  assert.equal(M.passwordProblem('korrekt-pferd'), null);
  assert.equal(M.passwordProblem(`a'"$\`\\ z`), null);
  assert.match(M.passwordProblem('kurz'), /mindestens 8/);
  assert.match(M.passwordProblem('x'.repeat(64)), /höchstens 63/);
  assert.match(M.passwordProblem('Schlüssel123'), /Umlaute/);
  assert.match(M.passwordProblem('langgenug '), /Leerzeichen/);
});

test('a suggestion is valid, easy to type and never the same', () => {
  const one = M.suggestPassword();
  assert.match(one, /^([a-km-np-z2-9]{5}-){3}[a-km-np-z2-9]{5}$/);
  assert.equal(M.passwordProblem(one), null);
  assert.notEqual(one, M.suggestPassword());
});

test('QR text escapes what the format needs', () => {
  assert.equal(M.wifiQrText('a;b', 'p"\\:,x'), 'WIFI:T:WPA;S:a\\;b;P:p\\"\\\\\\:\\,x;;');
});

test('administrators only, and only with a network', () => {
  assert.equal(card(M.MOCK_WIFIPASS, false), '');
  assert.equal(card({ ...M.MOCK_WIFIPASS, networks: [] }), '');
  assert.match(card(M.MOCK_WIFIPASS), /WLAN-Passwort ändern.*Familie \(4 Geräte\).*Gäste \(ausgeschaltet\)/s);
  assert.match(html('WifiPasswordTab', { api: M.createMockWifiPassApi('default', 1, false) }), /nur Administratoren/);
});

test('the field hides the password and is not filled from memory', () => {
  assert.match(card(M.MOCK_WIFIPASS), /type="password"[^>]*autoComplete="new-password"/);
});

test('locked: visible, but nothing can start', () => {
  const markup = card({ ...M.MOCK_WIFIPASS, released: false });
  assert.match(markup, /Noch gesperrt/);
  assert.match(markup, /<button type="submit"[^>]*disabled=""/);
});

test('the present password: behind a button, and never in the page before', () => {
  const one = { ...M.MOCK_WIFIPASS, networks: [M.MOCK_WIFIPASS.networks[0]] };
  assert.match(card(one), /Jetziges Passwort anzeigen/);
  assert.doesNotMatch(card(one), new RegExp(M.MOCK_CURRENT.Familie));
  assert.doesNotMatch(card(M.MOCK_WIFIPASS), /Jetziges Passwort/, 'only once a network is chosen');
  assert.doesNotMatch(card({ ...one, released: false }), /Jetziges Passwort/);
});

test('it says when routers disagree or are silent', async () => {
  const view = async scenario => text(html('CurrentView', { current: await M.createMockWifiPassApi(scenario).current('Familie') }));
  assert.match(await view('default'), /Jetziges Passwort: altes-passwort/);
  assert.doesNotMatch(await view('default'), /verschiedene|Nicht geantwortet/);
  assert.match(await view('differ'), /verschiedene Passwörter.*altes-passwort Router Dachboden, Router Flur.*noch-ein-altes Router Keller.*Nicht geantwortet: Router Labor/);
});

test('the same password again: stopped only when all routers have it', () => {
  const props = { network: M.MOCK_WIFIPASS.networks[0], routers: 4, password: 'altes-passwort', disabled: false, onStart: noop, onCancel: noop };
  assert.match(html('ConfirmPanel', { ...props, same: 'all' }), /disabled=""[^>]*>Jetzt ändern/);
  assert.match(M.sameText('all'), /schon dein jetziges Passwort/);
  assert.doesNotMatch(html('ConfirmPanel', { ...props, same: 'some' }), /disabled=""/);
  assert.match(M.sameText('some'), /mach einfach weiter/);
  assert.equal(M.sameText('none'), null);
  assert.equal(M.sameText(null), null);
});

test('the last question says what happens', () => {
  const markup = text(html('ConfirmPanel', { network: M.MOCK_WIFIPASS.networks[0], routers: 4, password: 'neues-passwort', disabled: false, onStart: noop, onCancel: noop }));
  assert.match(markup, /neues-passwort/);
  assert.match(markup, /Gerade sind 4 Geräte verbunden/);
  assert.match(markup, /kommt das alte Passwort nach etwa vier Minuten von selbst zurück/);
});

test('while it runs: the step, no way to close', () => {
  const markup = panel(M.mockRun({ phase: 'verifying' }), { offline: true });
  assert.match(markup, /aria-current="step">Nachsehen/);
  assert.match(text(markup), /Hängt dieses Gerät selbst an „Familie“/);
  assert.doesNotMatch(markup, /Schließen/);
});

test('only a router that does not answer can be left out', () => {
  const failed = (...states) => M.mockRun({ state: 'failed', reason: 'router_check', routers: withStates(...states) });
  const silent = { state: 'error', reason: 'no_answer' };
  const refused = { state: 'error', reason: 'login_refused' };
  assert.deepEqual(M.skippable(failed('ready', silent, 'ready', 'ready')).map(r => r.entry_id), ['e2']);
  assert.deepEqual(M.skippable(failed('ready', silent, refused, 'ready')), []);
  assert.deepEqual(M.skippable(failed(silent, silent, silent, silent)), []);
  assert.match(text(panel(failed('ready', silent, 'ready', 'ready'), { password: 'neues-passwort' })), /Ohne Router Dachboden ändern/);
});

test('afterwards: which devices are missing, and where the old password still is', () => {
  const devices = [{ mac: '02:00:00:00:00:01', name: 'Drucker', back: false }, { mac: '02:00:00:00:00:02', name: 'Handy', back: true }];
  const run = M.mockRun({ state: 'done', phase: 'saving', routers: withStates('saved', 'saved', 'saved', 'without'), devices, same_elsewhere: ['Garten'] });
  const words = text(panel(run, { password: 'neues-passwort' }));
  assert.match(words, /gilt auf 3 Routern/);
  assert.match(words, /1 Gerät fehlt noch, 1 von 2 sind wieder da/);
  assert.match(words, /Drucker/);
  assert.doesNotMatch(words, /Handy /);
  assert.match(words, /Das alte Passwort gilt noch für: Garten/);
  assert.match(words, /QR-Code für Handys zeigen/);
  assert.doesNotMatch(text(panel(run)), /QR-Code/);
});

test('every end has its own sentence; a mixed one is bad', () => {
  const heads = ['done', 'failed', 'reverted', 'mixed', 'interrupted'].map(state => M.runHead(M.mockRun({ state })));
  assert.equal(new Set(heads.map(h => h.text)).size, 5);
  assert.deepEqual(heads.map(h => h.tone), ['ok', 'warn', 'warn', 'bad', 'warn']);
});

test('every code of the backend has a text', () => {
  const engine = readFileSync(join(here, '../../../../wifi_pass_engine.py'), 'utf8');
  const shell = readFileSync(join(here, '../../../../wifi_pass_shell.py'), 'utf8');
  const model = readFileSync(join(here, '../../../../wifi_pass_model.py'), 'utf8');
  const codes = new Set([
    ...[...engine.matchAll(/_StopRun\("(\w+)"\)|reason = "(\w+)"/g)].map(m => m[1] ?? m[2]),
    ...[...shell.matchAll(/(?:fail|bad) ([a-z_]+)/g)].map(m => m[1]),
    ...[...model.matchAll(/BLOCK_\w+: Final = "(\w+)"/g)].map(m => m[1]),
  ]);
  const internal = ['not_applied', 'not_on_air', 'not_armed', 'busy', 'not_released'];
  assert.ok(codes.size > 12);
  for (const code of codes) if (!internal.includes(code)) assert.notEqual(M.reasonText(code), 'Das hat nicht geklappt.', code);
});

test('the client sends the password in the body only', async () => {
  const calls = [];
  const hass = { user: { is_admin: true }, callApi: async (...args) => { calls.push(args); return M.MOCK_WIFIPASS; } };
  await M.createWifiPassApi(() => hass).change('Familie', 'neues-passwort', ['e3']);
  assert.equal(calls.length, 1);
  assert.doesNotMatch(calls[0][1], /neues/);
  assert.deepEqual(calls[0][2], { ssid: 'Familie', password: 'neues-passwort', skip: ['e3'] });
});

test('the tab is there for administrators once it is installed', () => {
  const shown = () => M.getEnterpriseTabs().some(t => t.id === 'wifipass');
  M.installWifiPass(M.createMockWifiPassApi('default', 1, false));
  assert.equal(shown(), false);
  M.installWifiPass(M.createMockWifiPassApi());
  assert.equal(shown(), true);
});
