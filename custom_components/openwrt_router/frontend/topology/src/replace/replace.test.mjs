// Replacing a router: wording, steps and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/replace-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './replaceModel';",
        "export * from './replaceMock';",
        "export { createReplaceApi } from './replaceApi';",
        "export * from './ReplaceRouter';",
        "export { installReplace } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
        "export { TopologyFetchError } from '../api';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const html = (view, props) => renderToStaticMarkup(React.createElement(M[view], props));
const text = markup => markup.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const card = (state, admin = true) => html('ReplaceRouterCard', { api: M.createMockReplaceApi('default', 1, admin), initial: state });
const connect = (more = {}) => html('ConnectStep', {
  router: M.MOCK_REPLACE.routers[0], others: M.candidates(M.MOCK_REPLACE, 'e1'), locked: false, busy: false, onFile: noop, onPreview: noop, onCancel: noop, ...more,
});
const preview = (plan = {}, more = {}) => html('PreviewStep', {
  plan: { ...M.MOCK_PLAN, ...plan }, title: 'Router Flur', expert: false, locked: false, busy: false, onPorts: noop, onStart: noop, onCancel: noop, ...more,
});
const panel = (run, more = {}) => html('RunPanel', { run: M.mockRun(run), offline: false, sending: false, onUndo: noop, onClose: noop, ...more });
const button = (markup, label) => markup.match(new RegExp(`<button[^>]*>${label}`))?.[0];

test('administrators only', () => {
  assert.equal(card(M.MOCK_REPLACE, false), '');
  assert.match(html('ReplaceRouterTab', { api: M.createMockReplaceApi('default', 1, false) }), /nur Administratoren/);
});

test('every router says whether it is prepared, with its own button', () => {
  const markup = card(M.MOCK_REPLACE);
  assert.match(text(markup), /Router Flur Linksys E8450 Vorbereitet, Sicherung vom 21\.12\.2026 · antwortet gerade nicht/);
  assert.match(text(markup), /Router Keller Noch keine Sicherung/);
  assert.doesNotMatch(markup.match(/<button[^>]*aria-label="Router Flur ersetzen"[^>]*>/)[0], /disabled/);
  assert.match(markup.match(/<button[^>]*aria-label="Router Keller ersetzen"[^>]*>/)[0], /disabled/);
});

test('the closed card names a router that is gone, without an alarm', () => {
  const head = M.overview(M.MOCK_REPLACE);
  assert.equal(head.tone, 'unknown');
  assert.match(head.text, /Router Flur antwortet nicht/);
  const all = M.MOCK_REPLACE.routers.map(r => ({ ...r, online: true, backup: 'ready' }));
  assert.equal(M.overview({ ...M.MOCK_REPLACE, routers: all }).tone, 'ok');
  assert.match(M.overview({ ...M.MOCK_REPLACE, routers: all.map((r, i) => ({ ...r, backup: i ? 'none' : 'ready' })) }).text, /1 von 4/);
});

test('locked: preview yes, writing no', () => {
  assert.match(card({ ...M.MOCK_REPLACE, released: false }), /noch gesperrt/);
  assert.match(button(connect({ locked: true }), 'Startdatei'), /disabled/);
  assert.doesNotMatch(button(connect({ locked: true }), 'Angeschlossen'), /disabled/);
  assert.match(button(preview({}, { locked: true }), 'Jetzt umstellen'), /disabled/);
});

test('the new router is one that answers and is not the old one', () => {
  assert.deepEqual(M.candidates(M.MOCK_REPLACE, 'e1').map(r => r.entry_id), ['e2', 'e3', 'e4']);
  assert.deepEqual(M.candidates(M.MOCK_REPLACE, 'e2').map(r => r.entry_id), ['e3', 'e4']);
});

test('the preview: what a person has to do comes first', () => {
  const words = text(preview());
  assert.match(words, /Alt: Linksys E8450\. Neu: GL\.iNet GL-MT6000/);
  assert.match(words, /Darum kümmerst du dich selbst.*wireguard-tools, ddns-scripts.*Wird übernommen/);
  assert.match(words, /Wird übernommen.*WLANs mit ihren Passwörtern: Familie, Gäste/);
  assert.match(words, /so lange gibt es kein Internet/);
  assert.doesNotMatch(text(preview({ gateway: false })), /kein Internet/);
});

test('the sockets: in "Einfach" only when the choice matters', () => {
  assert.doesNotMatch(preview(), /<table/);
  assert.match(preview({}, { expert: true }), /<table/);
  assert.match(preview({ ports_matter: true }), /Neue Buchse für lan1/);
  const twice = [{ old: 'a', new: 'lan1', job: 'lan' }, { old: 'b', new: 'lan1', job: 'vlan' }, { old: 'c', new: null, job: 'lan' }, { old: 'd', new: null, job: 'lan' }];
  assert.deepEqual(M.doubled(twice), ['lan1']);
});

test('while it runs: the step, no way to close', () => {
  const markup = panel({ phase: 'restarting' }, { offline: true });
  assert.match(markup, /aria-current="step">Aufgaben übertragen/);
  assert.match(markup, /Das ist normal/);
  assert.doesNotMatch(markup, /<button/);
});

test('afterwards: check, then keep it or take it back', () => {
  const words = text(panel({ state: 'done', wifi: 4, can_undo: true, extra_entry: true, target_title: 'Neuer Router', warnings: ['ssh_key'] }));
  assert.match(words, /arbeitet jetzt als „Router Flur“/);
  assert.match(words, /4 von 4 WLANs senden/);
  assert.match(words, /doppelte Eintrag „Neuer Router“/);
  assert.match(words, /Bestätige den neuen im Configuration Manager/);
  assert.match(words, /Alles gut Zurücknehmen/);
  assert.match(text(panel({ state: 'unclear', reason: 'not_back' })), /Reset-Taste/);
  assert.doesNotMatch(text(panel({ state: 'failed', reason: 'no_answer' })), /Zurücknehmen/);
});

test('every end has its own sentence', () => {
  const heads = ['done', 'failed', 'reverted', 'unclear', 'interrupted'].map(state => M.runHead(M.mockRun({ state })));
  assert.equal(new Set(heads.map(h => h.text)).size, 5);
  assert.deepEqual(heads.map(h => h.tone), ['ok', 'warn', 'warn', 'bad', 'warn']);
});

test('every code of the backend has a text', () => {
  const read = name => readFileSync(join(here, `../../../../${name}.py`), 'utf8');
  const [engine, shell, model] = ['replace_engine', 'replace_shell', 'replace_model'].map(read);
  const found = (source, pattern) => [...source.matchAll(pattern)].map(m => m[1] ?? m[2]);
  const reasons = new Set([
    ...found(engine, /(?:_StopRun|ReplaceError)\("(\w+)"\)|reason = (?:run\.reason or )?"(\w+)"/g),
    ...found(shell, /(?:fail|bad) ([a-z_]+)/g), ...found(model, /BLOCK_\w+: Final = "(\w+)"/g), ...found(model, /return "(address_\w+)"/g),
    'backup_none', 'backup_locked', 'backup_no_archive',
  ]);
  assert.ok(reasons.size > 25);
  const internal = ['not_armed', 'not_applied'];
  for (const code of reasons) if (!internal.includes(code)) assert.notEqual(M.reasonText(code), 'Das hat nicht geklappt.', code);
  const items = new Set(found(model, /note\(\s*"(\w+)"/g));
  assert.ok(items.size > 25);
  for (const code of items) assert.notEqual(M.itemText({ code, state: 'missing', names: [] }), code);
  for (const code of found(engine, /warnings\.append\("(\w+)"\)/g)) assert.ok(M.WARNING[code], code);
});

test('a refusal is explained, anything else stays general', () => {
  assert.match(M.errorText(new M.TopologyFetchError('x', 409, 'old_alive')), /Stecker/);
  assert.match(M.errorText(new Error('x')), /in einer Minute/);
});

test('the client: routes and bodies', async () => {
  const calls = [];
  const api = M.createReplaceApi(() => ({ user: { is_admin: true }, callApi: async (...args) => { calls.push(args); return {}; } }));
  await api.preview('e1', 'e2', { lan1: null });
  await api.start('rpl_1');
  await api.close();
  assert.deepEqual(calls.map(c => [c[0], c[1], c[2]]), [
    ['POST', 'openwrt_router/replace/preview', { old: 'e1', target: 'e2', ports: { lan1: null } }],
    ['POST', 'openwrt_router/replace/start', { preview_id: 'rpl_1' }],
    ['POST', 'openwrt_router/replace/close', {}],
  ]);
  assert.deepEqual([...M.bytesOf(btoa('\x1f\x8b'))], [0x1f, 0x8b]);
});

test('the tab is there for administrators once it is installed', () => {
  const shown = () => M.getEnterpriseTabs().some(t => t.id === 'replace');
  M.installReplace(M.createMockReplaceApi('default', 1, false));
  assert.equal(shown(), false);
  M.installReplace(M.createMockReplaceApi());
  assert.equal(shown(), true);
});
